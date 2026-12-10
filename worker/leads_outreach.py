"""Captación directa de clientes — outreach 1:1 a leads con EMAIL verificado en OSM.

Reglas duras:
- NUNCA se inventa un email: solo se contacta leads cuyo correo viene de la
  etiqueta pública OSM (email/contact:email) o de un contacto real previo.
- Nunca más de `daily_cap` contactos/día (compartido con todo el canal).
- Supresiones y topes del MAILER se respetan siempre (send_email).
- Sin duplicados: no se vuelve a contactar un negocio si ya hubo envío/dry_run
  a esa dirección en los últimos 30 días.
- Todo mensaje lleva el pie de baja y se copia a la etiqueta IMAP WORKERIA.
"""
from . import emailer

CAMPAIGN = "hunter_outreach"
_SERVICES = {
    "sin_sitio_web": (["landing_page_copy", "seo_articles_pack"],
                      "Notamos que tu negocio aún no tiene sitio web propio."),
    "desactualizado": (["landing_page_copy", "social_calendar_30"],
                       "Notamos que tu presencia digital podría estrenar una landing actual."),
}


def _catalog_map(keys):
    from .catalog import load_catalog
    items = {i["key"]: i for i in load_catalog()}
    return [items[k] for k in keys if k in items]


def compose_message(lead):
    name = (lead.get("name") or "tu negocio").strip()[:80]
    keys, hook = _SERVICES.get(lead.get("digital_need") or "sin_sitio_web",
                               _SERVICES["sin_sitio_web"])
    services = _catalog_map(keys)
    svc_lines = "\n".join(
        f"• {s['name']} — USD {s['price_usd']:.0f} (entrega ~{s['delivery_days']} días, 1 revisión)"
        for s in services)
    body = (f"Hola {name},\n\n"
            f"{hook} Nos especializamos en ayudar a negocios locales a ganar presencia "
            f"digital sin vueltas ni costos de entrada.\n\n"
            f"Algunas opciones que podemos arrancar esta misma semana:\n"
            f"{svc_lines}\n\n"
            f"Si te sirve, respondeme este correo y te cuento los detalles sin compromiso.\n\n"
            f"Un abrazo,\nSebastián — WORKERIA")
    subject = f"{name} — una idea para tu negocio online"
    return subject, body


def pending_leads(db, limit=10):
    """Leads nuevos CON email y sin contacto previo en 30 días."""
    rows = db.query(
        "SELECT * FROM leads WHERE status='new' AND COALESCE(email,'') != '' "
        "ORDER BY found_at DESC LIMIT ?", (int(limit) * 3,))
    out = []
    for lead in rows:
        dup = db.query_one(
            "SELECT 1 FROM outreach_log WHERE to_ref = ? AND detail LIKE ? "
            "AND created_at > datetime('now', '-30 days') LIMIT 1",
            (lead["email"].strip().lower(), f"campaña={CAMPAIGN}%"))
        if dup:
            continue
        out.append(lead)
        if len(out) >= int(limit):
            break
    return out


def process_new_leads(config, db, limit=10):
    c = (config or {}).get("email") or {}
    results = []
    for lead in pending_leads(db, limit=limit):
        email = lead["email"].strip().lower()
        if emailer.is_suppressed(db, email):
            db.execute("UPDATE leads SET status='suppressed' WHERE id=?", (lead["id"],))
            results.append({"lead": lead["name"], "status": "suppressed"})
            continue
        subject, body = compose_message(lead)
        res = emailer.send_email(config, db, email, subject, body,
                                 lang="es", campaign=CAMPAIGN,
                                 allow_real_send=True)
        if res.get("status") == "sent":
            db.execute("UPDATE leads SET status='contacted' WHERE id=?", (lead["id"],))
            db.activity("HUNTER", f"Captación → {lead['name']} <{email}> enviado (id {res.get('message_id')})",
                        "success")
            results.append({"lead": lead["name"], "status": "sent",
                            "message_id": res.get("message_id")})
        elif res.get("status") == "dry_run":
            results.append({"lead": lead["name"], "status": "dry_run"})
        elif "límite diario" in (res.get("detail") or ""):
            results.append({"lead": lead["name"], "status": "daily_cap_reached"})
            break
        else:
            results.append({"lead": lead["name"], "status": "failed",
                            "detail": res.get("detail")})
    sent = sum(1 for r in results if r["status"] == "sent")
    drafted = sum(1 for r in results if r["status"] == "dry_run")
    return {"checked": len(results), "sent": sent, "drafted": drafted,
            "results": results[:20]}
