"""Pedidos entrantes por el portal HTTPS público (Supabase) → pedidos locales.

Arquitectura:
- El portal estático (Vercel) inserta en la tabla `worker_orders` de Supabase
  con la key PUBLISHABLE (pública, segura para el navegador).
- RLS: anon/publishable solo puede INSERT (jamás SELECT). Nadie lee pedidos
  de otros desde Internet.
- WORKER (tu Mac) usa una key SECRET local (config.local.json, nunca git)
  para LEER los pedidos pendientes y marcarlos importados.
- NUNCA se confía en el precio enviado por el cliente: el monto se recalcula
  desde el catálogo por service_key. Claves de servicio fuera del catálogo
  se marcan rechazadas (no se pierden, quedan auditables).
"""
import json

from . import orders as orders_mod
from .net import http_json

TABLE = "worker_orders"


def _cfg(config):
    return (config or {}).get("cloud_orders") or {}


def is_configured(config):
    c = _cfg(config)
    return bool(c.get("enabled") and c.get("supabase_url") and c.get("secret_key"))


def fetch_pending(config, limit=20):
    """GET de pedidos sin importar. Nunca lanza: devuelve (rows, detail)."""
    c = _cfg(config)
    if not is_configured(config):
        return [], "portal HTTPS no configurado (cloud_orders.enabled + supabase_url + secret_key)"
    url = f"{c['supabase_url'].rstrip('/')}/rest/v1/{TABLE}?imported=eq.false&select=*&order=created_at.asc&limit={int(limit)}"
    headers = {"apikey": c["secret_key"], "Authorization": f"Bearer {c['secret_key']}"}
    status, data = http_json(url, headers=headers, timeout=20)
    if status != 200:
        return [], f"Supabase HTTP {status}: {str(data)[:200]}"
    if not isinstance(data, list):
        return [], f"respuesta inesperada: {str(data)[:200]}"
    return data, None


def mark_imported(config, cloud_id, public_id=None, reason=None):
    c = _cfg(config)
    url = f"{c['supabase_url'].rstrip('/')}/rest/v1/{TABLE}?id=eq.{cloud_id}"
    headers = {"apikey": c["secret_key"], "Authorization": f"Bearer {c['secret_key']}",
               "Content-Type": "application/json", "Prefer": "return=minimal"}
    body = {"imported": True, "worker_ref": public_id or ("rejected: " + (reason or "desconocido"))[:200]}
    status, data = http_json(url, method="PATCH", headers=headers, body=body, timeout=20)
    return status < 300


def import_pending(config, db):
    """Importa pedidos del portal HTTPS. Devuelve resumen."""
    rows, err = fetch_pending(config)
    if err:
        return {"ok": False, "detail": err, "imported": 0, "rejected": 0}
    imported = rejected = 0
    from .catalog import load_catalog
    catalog_keys = {item["key"] for item in load_catalog()}
    for row in rows:
        service_key = str(row.get("service_key") or "").strip()
        name = str(row.get("client_name") or "").strip()[:120]
        contact = str(row.get("client_contact") or "").strip()[:160]
        message = str(row.get("message") or "").strip()[:2000]
        lang = str(row.get("lang") or "es")[:8]
        cloud_id = row.get("id")
        reason = None
        if service_key not in catalog_keys:
            reason = f"service_key fuera del catálogo: {service_key[:64]}"
        elif not name or not contact:
            reason = "faltan nombre o contacto"
        if reason:
            mark_imported(config, cloud_id, reason=reason)
            db.activity("PORTAL", f"Pedido cloud rechazado ({cloud_id}): {reason}", "warn")
            rejected += 1
            continue
        # Contacto: puede ser email o teléfono/whatsapp — email va a client_email
        import re
        email = contact if re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", contact) else ""
        try:
            order = orders_mod.create_order(
                db, service_key, name, email or contact,
                lang=lang, notes=f"Contacto: {contact}\nMensaje: {message}"[:2000],
                deposit_pct=0.5)
            db.execute("UPDATE orders SET source='portal_cloud', cloud_id=? WHERE id=?",
                       (str(cloud_id), order["id"]))
            mark_imported(config, cloud_id, public_id=order["public_id"])
            db.activity("PORTAL", f"Pedido cloud importado → {order['public_id']} ({service_key})", "success")
            imported += 1
        except Exception as e:
            # Error transitorio: NO marcar importado para reintentar en el próximo ciclo
            db.activity("PORTAL", f"Error importando pedido cloud {cloud_id}: {e}", "error")
    return {"ok": True, "imported": imported, "rejected": rejected, "pending_seen": len(rows)}
