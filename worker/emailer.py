"""Canal comercial por correo — SMTP (envío) + IMAP (registro de respuestas).

Garantías:
- DESHABILITADO por defecto; no se envía nada sin email.enabled=true.
- auth opcional pero siempre: daily_cap (por defecto 10), pie de baja
  obligatorio, lista de supresión (suppressions), registro en outreach_log.
- dry_run por defecto: los envíos reales requieren enabled Y auto_send
  (o aprobación explícita por pedido).
- Sin dependencias externas: smtplib/imaplib de la biblioteca estándar.
"""
import hashlib
import imaplib
import re
import smtplib
import ssl
from email.message import EmailMessage

FOOTER_ES = "\n\n---\nSi no querés recibir más mensajes, respondé 'baja' y no te escribimos más."
FOOTER_PT = "\n\n---\nSe não quiser mais mensagens, responda 'sair' e não enviaremos mais nada."
FOOTER_EN = "\n\n---\nIf you don't want more messages, reply 'unsubscribe' and we won't email again."
FOOTERS = {"es": FOOTER_ES, "pt": FOOTER_PT, "en": FOOTER_EN}


def _cfg(config):
    return (config or {}).get("email") or {}


def is_configured(config):
    c = _cfg(config)
    return bool(c.get("enabled") and c.get("smtp_host") and c.get("smtp_user"))


def is_suppressed(db, email_addr):
    email_addr = (email_addr or "").strip().lower()
    if not email_addr:
        return True
    row = db.query_one("SELECT 1 FROM suppressions WHERE email=?", (email_addr,))
    return row is not None


def suppress(db, email_addr, reason="baja solicitada"):
    email_addr = (email_addr or "").strip().lower()
    if not email_addr:
        return
    db.execute("INSERT OR IGNORE INTO suppressions(email, reason) VALUES (?,?)",
               (email_addr, reason))


def sent_today(db):
    row = db.query_one(
        "SELECT COUNT(*) c FROM outreach_log WHERE status='sent' AND created_at > datetime('now','start of day')")
    return int(row["c"] if row else 0)


def send_email(config, db, to_addr, subject, body, lang="es", campaign="manual",
               allow_real_send=False):
    """Envía (o registra como dry_run) un correo comercial autorizado."""
    c = _cfg(config)
    email_addr = (to_addr or "").strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email_addr or ""):
        return {"ok": False, "detail": "destinatario inválido"}
    if is_suppressed(db, email_addr):
        return {"ok": False, "detail": "destinatario en lista de supresión"}
    cap = int(c.get("daily_cap", 10))
    if sent_today(db) >= cap:
        return {"ok": False, "detail": f"límite diario alcanzado ({cap}/día)"}
    full_body = body.rstrip() + FOOTERS.get(lang, FOOTER_ES)
    body_hash = hashlib.sha256((subject + full_body).encode("utf-8")).hexdigest()
    dry_run = not (allow_real_send and c.get("enabled") and c.get("auto_send"))
    if dry_run:
        db.execute(
            "INSERT INTO outreach_log(channel, to_ref, subject, body_hash, status, detail) VALUES ('email',?,?,?,'dry_run',?)",
            (email_addr, subject[:200], body_hash, f"campaña={campaign}; no enviado (auto_send/aprobación pendiente)"))
        return {"ok": True, "status": "dry_run", "detail": "borrador registrado; activar email.enabled + negotiation.auto_reply o aprobar para enviar"}
    msg = EmailMessage()
    msg["From"] = f'{c.get("from_name", "WORKER")} <{c.get("smtp_user")}>'
    msg["To"] = email_addr
    msg["Subject"] = subject[:200]
    msg.set_content(full_body)
    try:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(c["smtp_host"], int(c.get("smtp_port", 465)), context=context, timeout=30) as server:
            server.login(c["smtp_user"], c.get("smtp_password", ""))
            server.send_message(msg)
        db.execute(
            "INSERT INTO outreach_log(channel, to_ref, subject, body_hash, status, detail) VALUES ('email',?,?,?,'sent',?)",
            (email_addr, subject[:200], body_hash, f"campaña={campaign}"))
        from . import followup
        followup.schedule_from_send(db, email_addr, campaign, subject, body, lang=lang)
        return {"ok": True, "status": "sent"}
    except Exception as e:
        db.execute(
            "INSERT INTO outreach_log(channel, to_ref, subject, body_hash, status, detail) VALUES ('email',?,?,?,'failed',?)",
            (email_addr, subject[:200], body_hash, str(e)[:300]))
        return {"ok": False, "status": "failed", "detail": str(e)}


def check_replies(config, db, limit=20):
    """Lee respuestas no vistas vía IMAP y registra bajas/respuestas."""
    c = _cfg(config)
    if not (c.get("enabled") and c.get("imap_host") and c.get("smtp_user")):
        return {"ok": False, "detail": "IMAP no configurado", "replies": 0}
    found = 0
    try:
        with imaplib.IMAP4_SSL(c["imap_host"], int(c.get("imap_port", 993)), timeout=30) as imap:
            imap.login(c["smtp_user"], c.get("smtp_password", ""))
            imap.select("INBOX")
            status, data = imap.search(None, "UNSEEN")
            ids = (data[0] or b"").split()[-limit:]
            for num in ids:
                status, msg_data = imap.fetch(num, "(RFC822)")
                raw = msg_data[0][1] if msg_data and msg_data[0] else b""
                text = raw.decode("utf-8", errors="replace")
                lower = text.lower()
                from_match = re.search(r"^From:.*?<([^>]+)>", text, re.IGNORECASE | re.MULTILINE)
                from_addr = (from_match.group(1) if from_match else "").lower() or None
                from . import intent as intent_mod
                body_text = text[:2000]
                kind = intent_mod.classify(body_text)
                if kind == "unsubscribe":
                    if from_addr:
                        suppress(db, from_addr, "baja por respuesta de correo")
                        from . import followup as _fu
                        _fu.mark_suppressed(db, from_addr)
                    db.execute(
                        "INSERT INTO outreach_log(channel, to_ref, subject, status, detail) VALUES ('email',?,?,'unsubscribe',?)",
                        (from_addr, "(respuesta)", "baja procesada por respuesta"))
                    found += 1
                    continue
                else:
                    if from_addr:
                        from . import followup as _fu
                        _fu.mark_replied(db, from_addr)
                db.execute(
                    "INSERT INTO outreach_log(channel, to_ref, subject, status, detail) VALUES ('email',?,?,'replied',?)",
                    (from_addr, f"(respuesta: {kind})", "respuesta capturada de tu bandeja"))
                _register_intent(config, db, from_addr, body_text, kind)
                found += 1
        return {"ok": True, "replies": found}
    except Exception as e:
        return {"ok": False, "detail": str(e)[:300], "replies": 0}


def _register_intent(config, db, from_addr, body_text, kind):
    """Registra la intención; si es aceptación comercial, crea el pedido.

    Aceptación detectada → negotiations(intent='accept') + pedido pending_payment
    en el catálogo (monto real del catálogo, nunca del email del cliente).
    Nada se envía al cliente sin email.enabled + auto_send (o aprobación).
    """
    from .negotiator import _policy_for
    from . import modes, orders as orders_mod
    auto = modes.allows(config, "create_order") or (config.get("negotiation") or {}).get("auto_reply")
    item = _policy_for(body_text)
    try:
        if kind == "accept":
            if item is not None:
                order = orders_mod.create_order(
                    db, item["key"], from_addr or "cliente por email", from_addr or "",
                    lang="es", notes=f"Aceptación detectada en respuesta de correo: {body_text[:600]}")
                db.execute("UPDATE orders SET source='direct' WHERE id=?", (order["id"],))
                db.execute(
                    "INSERT INTO negotiations(order_id, lang, incoming, draft, decision, status, intent) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (order["id"], "es", body_text[:2000],
                     "Aceptación detectada automáticamente; pedido creado pending_payment.",
                     "accept_detected", "auto_order_created" if auto else "pending_approval", "accept"))
                db.activity("MAILER", f"ACEPTACIÓN de {from_addr} → pedido {order['public_id']} ({item['key']})",
                            "success")
            else:
                db.execute(
                    "INSERT INTO negotiations(lang, incoming, draft, decision, status, intent) VALUES (?,?,?,?,?,?)",
                    ("es", body_text[:2000], "Aceptación detectada pero no mapea a un servicio del catálogo; revisarla.",
                     "accept_detected", "pending_approval", "accept"))
                db.activity("MAILER", f"Aceptación de {from_addr} sin servicio identificable — requiere tu revisión", "warn")
        else:
            db.execute(
                "INSERT INTO negotiations(lang, incoming, draft, decision, status, intent) VALUES (?,?,?,?,?,?)",
                ("es", body_text[:2000], None, kind, "pending_approval", kind))
    except Exception as e:
        db.activity("MAILER", f"Error registrando intención ({kind}) de {from_addr}: {e}", "error")
