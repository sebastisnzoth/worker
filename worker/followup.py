"""Seguimiento comercial persistente — sin spam, sin duplicados.

Reglas duras:
- Máximo MAX_ATTEMPTS seguimientos por (email, campaign).
- Cada seguimiento respeta el tope diario del MAILER (daily_cap) y la lista
  de supresión — aquí no se envía nada que MAILER/email.py no permita.
- Toda respuesta del cliente detiene la cadencia (status='replied').
- Bajas → supresión + status='suppressed'.
- Si el envío fue "dry_run" (email no configurado / sin auto_send) NO consume
  intentos: el seguimiento queda programado para cuando el canal esté activo.
"""
import hashlib

MAX_ATTEMPTS = 2
FOLLOWUP_DAYS = 4


def _norm(email):
    return (email or "").strip().lower()


def schedule_followup(db, email, campaign, subject, body, lang="es", days=FOLLOWUP_DAYS):
    email = _norm(email)
    if not email or "@" not in email:
        return {"scheduled": False, "reason": "email inválido"}
    cur = db.execute(
        "INSERT OR IGNORE INTO followups(email, campaign, subject, body, lang, next_at) "
        "VALUES (?,?,?,?,?, datetime('now', ?))",
        (email, campaign[:60], (subject or "")[:200], (body or "")[:2000], lang,
         f"+{int(days)} days"))
    return {"scheduled": cur.rowcount > 0}


def mark_replied(db, email):
    email = _norm(email)
    if not email:
        return 0
    cur = db.execute(
        "UPDATE followups SET status='replied', updated_at=datetime('now') "
        "WHERE email=? AND status IN ('pending','exhausted')", (email,))
    return cur.rowcount


def mark_suppressed(db, email):
    email = _norm(email)
    if not email:
        return 0
    cur = db.execute(
        "UPDATE followups SET status='suppressed', updated_at=datetime('now') WHERE email=?",
        (email,))
    return cur.rowcount


def due_followups(db, limit=10):
    return db.query(
        "SELECT * FROM followups WHERE status='pending' AND attempts < ? "
        "AND next_at <= datetime('now') ORDER BY next_at LIMIT ?",
        (MAX_ATTEMPTS, int(limit)))


def pending_count(db):
    row = db.query_one("SELECT COUNT(*) c FROM followups WHERE status='pending'")
    return int(row["c"]) if row else 0


def process_due(config, db, limit=10):
    """Envía los seguimientos vencidos respetando todas las guardas del MAILER."""
    from . import emailer
    results = []
    for item in due_followups(db, limit=limit):
        to = item["email"]
        res = emailer.send_email(
            config, db, to,
            subject=item.get("subject") or "(seguimiento)",
            body=item.get("body") or "",
            lang=item.get("lang") or "es",
            campaign=f"followup:{item['campaign']}",
            allow_real_send=True)
        status = res.get("status")
        if status == "sent":
            db.execute(
                "UPDATE followups SET attempts = attempts + 1, "
                "status = CASE WHEN attempts + 1 >= ? THEN 'done' ELSE 'pending' END, "
                "next_at = datetime('now','+4 days'), updated_at=datetime('now'), last_error=NULL "
                "WHERE id=?", (MAX_ATTEMPTS, item["id"]))
            results.append({"email": to, "status": "sent", "attempt": item["attempts"] + 1})
        elif status == "dry_run":
            # No consume intentos: se reintenta cuando el canal esté activo
            db.execute(
                "UPDATE followups SET next_at = datetime('now','+1 days'), updated_at=datetime('now'), "
                "last_error='dry_run (canal no activo)' WHERE id=?", (item["id"],))
            results.append({"email": to, "status": "deferred_dry_run"})
        elif res.get("ok") is False and "supresión" in (res.get("detail") or ""):
            mark_suppressed(db, to)
            results.append({"email": to, "status": "suppressed"})
        else:
            db.execute(
                "UPDATE followups SET attempts = attempts + 1, "
                "status = CASE WHEN attempts + 1 >= ? THEN 'exhausted' ELSE 'pending' END, "
                "next_at = datetime('now','+1 days'), updated_at=datetime('now'), last_error=? "
                "WHERE id=?", (MAX_ATTEMPTS, (res.get("detail") or "error")[:300], item["id"]))
            results.append({"email": to, "status": "failed", "detail": res.get("detail")})
    return {"processed": len(results), "results": results}


def schedule_from_send(db, to_email, campaign, subject, body, lang="es", days=FOLLOWUP_DAYS):
    """Programa seguimiento tras un envío real (no tras un dry-run)."""
    return schedule_followup(db, to_email, campaign,
                             subject=f"Re: {(subject or '')[:120]}",
                             body=("Hola de nuevo — te escribo por si quedó alguna duda sobre "
                                   "tu pedido/propuesta. Si no es el momento, respondé 'baja' y "
                                   "no te molesto más.\n\n" + (body or "")[:1500]),
                             lang=lang, days=days)
