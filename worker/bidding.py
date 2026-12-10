"""Postulación real en Freelancer (API oficial) con política y tope diarios.

Reglas duras:
- NUNCA se envía una puja sin: platforms.freelancer.enabled + token OAuth2
  + config bidding.enabled + decisión 'place' (aprobada) + política OK
  + presupuesto >= min_budget_usd + score >= min_score + cupo diario libre.
- bidding.live=false (default): "simulación en seco" — devuelve exactly lo que
  se enviaría, registra nada fuera del sistema, CERO red y CERO postulaciones.
- No se gasta dinero en postulaciones (las pujas de Freelancer son sin costo).
- Nunca se reintenta automáticamente un envío: una puja pudo salir aunque la
  respuesta se perdió; el reintento ciego duplica propuestas en la plataforma.
- Identidad y experiencia: se usa el perfil existente del usuario. WORKER no
  inventa credenciales; la descripción la redacta desde la propuesta aprobada.
- Entorno: platforms.freelancer.sandbox=true → puja de prueba en freelancer-sandbox.com;
  false → producción. Por defecto sandbox=true (config.json) para no postular en serio sin verlo.
- Una postulación SOLO cuenta como enviada con evidencia externa (external_id = bid id
  devuelto por la API). Ante timeout/5xx queda status='uncertain' — jamás se reintenta solo.
"""
from datetime import datetime

from .search import freelancer as fl

DAILY_STATUSES = ("sent",)  # propuestas realmente enviadas o bids con external_id


def _bid_cfg(config):
    return (config or {}).get("bidding") or {}


def policy_check(config, opportunity):
    """¿La oportunidad y el usuario cumplen la política para postular?"""
    cfg = _bid_cfg(config)
    if not cfg.get("enabled", False):
        return {"ok": False, "reason": "bidding.enabled=false (postulación deshabilitada)"}
    plat = ((config or {}).get("platforms") or {}).get("freelancer") or {}
    if opportunity.get("source") != "freelancer":
        return {"ok": False, "reason": "push automático solo implementado para Freelancer (Workana: manual; Upwork: OAuth aprobado por Upwork)"}
    if not plat.get("enabled"):
        return {"ok": False, "reason": "platforms.freelancer.enabled=false"}
    if not fl._token(config):
        return {"ok": False, "reason": "sin token (platforms.freelancer.api_key o WORKER_FREELANCER_TOKEN)"}
    budget = opportunity.get("budget_usd")
    min_budget = float(cfg.get("min_budget_usd", 50))
    if budget is not None and budget < min_budget:
        return {"ok": False, "reason": f"presupuesto USD {budget:.0f} < mínimo USD {min_budget:.0f}"}
    score = opportunity.get("score")
    min_score = float(cfg.get("min_score", 60))
    if score is not None and score < min_score:
        return {"ok": False, "reason": f"score {score} < mínimo {min_score}"}
    return {"ok": True}


def bids_today(db):
    row = db.query_one(
        "SELECT COUNT(*) c FROM proposals WHERE external_id IS NOT NULL "
        "AND created_at > datetime('now','start of day')")
    return int(row["c"] if row else 0)


def approved_unsent(db, limit=20):
    """Propuestas APROBADAS con fuente Freelancer y sin evidencia de envío."""
    return db.query(
        "SELECT p.id proposal_id, p.opportunity_id, p.text, p.lang, o.title, o.url "
        "FROM proposals p JOIN opportunities o ON o.id = p.opportunity_id "
        "WHERE p.status='approved' AND COALESCE(p.external_id,'') = '' "
        "  AND o.source='freelancer' ORDER BY p.id LIMIT ?", (int(limit),))


def bid_evidence(db, limit=10):
    """Últimas postulaciones con evidencia externa (bid id) — lo que el panel muestra."""
    return db.query(
        "SELECT p.id proposal_id, p.external_id, p.sent_at, p.opportunity_id, o.title, o.url "
        "FROM proposals p LEFT JOIN opportunities o ON o.id = p.opportunity_id "
        "WHERE p.status='sent' AND COALESCE(p.external_id,'') != '' "
        "ORDER BY p.id DESC LIMIT ?", (int(limit),))


def place_bid(config, db, opportunity_id, proposal_text, amount_usd,
              period_days=7, milestone_percentage=50, proposal_id=None):
    """Coloca una puja real (o dry-run si bidding.live=false). Devuelve dict.

    Si proposal_id viene dado (propuesta ya aprobada), se actualiza esa fila;
    si no, se inserta una nueva en estado sending→sent/uncertain."""
    opp = db.query_one("SELECT * FROM opportunities WHERE id=?", (opportunity_id,))
    if not opp:
        return {"ok": False, "reason": "oportunidad inexistente"}
    check = policy_check(config, opp)
    if not check["ok"]:
        return check
    cfg = _bid_cfg(config)
    cap = int(cfg.get("daily_cap", 5))
    if bids_today(db) >= cap:
        return {"ok": False, "reason": f"cupo diario de pujas alcanzado ({cap}/día)"}
    live = bool(cfg.get("live", False))
    sandbox = bool(((config or {}).get("platforms") or {}).get("freelancer", {}).get("sandbox", False))
    project_id = None
    url = opp.get("url") or ""
    try:
        project_id = int(url.rstrip("/").split("/")[-1])
    except (ValueError, IndexError):
        pass
    if not live:
        return {"ok": True, "status": "dry_run",
                "detail": "dry_run: no se postuló. Activá bidding.live=true (y relanzá) para postular de verdad.",
                "would_send": {"project_id": project_id, "amount_usd": amount_usd,
                               "period_days": period_days,
                               "milestone_percentage": milestone_percentage,
                               "description": (proposal_text or "")[:2000]}}
    if not project_id:
        return {"ok": False, "reason": f"no se pudo extraer project_id de la URL: {url[:120]}"}
    # ENVÍO REAL — sin reintentos automáticos por diseño.
    if proposal_id:
        db.execute("UPDATE proposals SET status='sending' WHERE id=?", (proposal_id,))
        prop_id = int(proposal_id)
    else:
        db.execute(
            "INSERT INTO proposals(opportunity_id, lang, text, status) VALUES (?,?,?,'sending')",
            (opportunity_id, "es", (proposal_text or "")[:4000]))
        prop_id = db.query_one("SELECT last_insert_rowid() AS id")["id"]
    try:
        result = fl.create_bid(config, project_id, amount_usd, period_days=period_days,
                               milestone_percentage=milestone_percentage,
                               description=proposal_text or "")
    except Exception as e:
        # AMBIGUO: la API pudo haber aceptado la puja aunque la respuesta se perdió.
        # Jamás se reintenta solo; queda 'uncertain' hasta que la revises en Freelancer.
        import json as _json
        db.execute("UPDATE proposals SET status='uncertain', bid_meta=? WHERE id=?",
                   (_json.dumps({"error": str(e)[:300], "sandbox": sandbox}), prop_id))
        db.activity("SALES", f"Puja Freelancer AMBIGUA (proyecto {project_id}): {str(e)[:150]} — revisá Freelancer antes de repetir", "warn")
        return {"ok": False, "reason": str(e)[:300], "proposal_id": prop_id, "status": "uncertain",
                "detail": "NO se reintentó automáticamente. Revisá en el panel de Freelancer si la puja salió antes de repetir."}
    import json as _json
    bid_obj = (result.get("result") if isinstance(result, dict) else None) or {}
    external_id = str(bid_obj.get("id") or bid_obj.get("bid_id") or result.get("id") or "")
    db.execute(
        "UPDATE proposals SET status='sent', sent_at=datetime('now'), external_id=?, bid_meta=? WHERE id=?",
        (external_id or None, _json.dumps({"raw_keys": list(result.keys())[:10],
                                           "amount_usd": amount_usd,
                                           "sandbox": sandbox,
                                           "project_id": project_id,
                                           "at": datetime.now().isoformat(timespec="seconds")}), prop_id))
    db.execute("UPDATE opportunities SET status='proposed' WHERE id=?", (opportunity_id,))
    db.activity("SALES", f"Puja Freelancer #{external_id or '?'} enviada (proyecto {project_id}, USD {amount_usd}, {'SANDBOX' if sandbox else 'PRODUCCIÓN'})", "success")
    return {"ok": True, "status": "sent", "external_id": external_id, "proposal_id": prop_id,
            "sandbox": sandbox}
