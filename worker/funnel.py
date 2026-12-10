"""FUNNEL — conteos comerciales REALES desde SQLite (cero simulaciones).

Una postulación cuenta como ENVIADA únicamente con evidencia externa
(`proposals.external_id` poblado por Freelancer / Message-ID del MAILER).
Todo lo demás se reporta como pendiente o bloqueado — nunca como éxito.
"""


def counts(db):
    q1 = lambda sql, p=(): (db.query_one(sql, p) or {}) or {}

    found = q1("SELECT COUNT(*) c FROM opportunities").get("c", 0)
    bids_sent = q1(
        "SELECT COUNT(*) c FROM proposals p JOIN opportunities o ON o.id = p.opportunity_id "
        "WHERE p.status='sent' AND COALESCE(p.external_id,'') != '' AND o.source='freelancer'").get("c", 0)
    email_proposals_sent = q1(
        "SELECT COUNT(*) c FROM proposals p LEFT JOIN opportunities o ON o.id = p.opportunity_id "
        "WHERE p.status='sent' AND COALESCE(p.external_id,'') != '' AND COALESCE(o.source,'') != 'freelancer'").get("c", 0)
    proposals_pending = q1("SELECT COUNT(*) c FROM proposals WHERE status='pending_approval'").get("c", 0)
    approved_unsent = q1(
        "SELECT COUNT(*) c FROM proposals p JOIN opportunities o ON o.id = p.opportunity_id "
        "WHERE p.status='approved' AND COALESCE(p.external_id,'') = '' AND o.source='freelancer'").get("c", 0)
    uncertain = q1("SELECT COUNT(*) c FROM proposals WHERE status='uncertain'").get("c", 0)
    contacted = q1("SELECT COUNT(*) c FROM outreach_log WHERE status='sent'").get("c", 0)
    replies = q1("SELECT COUNT(*) c FROM negotiations").get("c", 0)
    accepts = q1("SELECT COUNT(*) c FROM negotiations WHERE intent='accept'").get("c", 0)
    contracts = q1("SELECT COUNT(*) c FROM contracts WHERE status != 'cancelled'").get("c", 0)
    jobs_done = q1("SELECT COUNT(*) c FROM contracts WHERE status IN ('delivered','paid')").get("c", 0)
    deliveries = q1("SELECT COUNT(*) c FROM deliveries").get("c", 0)
    orders_completed = q1("SELECT COUNT(*) c FROM orders WHERE status='completed'").get("c", 0)
    collected = q1(
        "SELECT COALESCE(SUM(amount_usd),0) s, COUNT(*) n FROM ledger "
        "WHERE kind='income' AND verified=1 AND COALESCE(sandbox,0)=0")
    collected_sandbox = q1(
        "SELECT COALESCE(SUM(amount_usd),0) s, COUNT(*) n FROM ledger "
        "WHERE kind='income' AND verified=1 AND COALESCE(sandbox,0)=1")
    pending_usd = q1(
        "SELECT COALESCE(SUM(amount_usd),0) s FROM ledger "
        "WHERE kind='income' AND verified=0")

    return {
        "projects_found": int(found),
        "bids_sent": int(bids_sent),                      # postulaciones en plataformas (con bid id)
        "proposals_email_sent": int(email_proposals_sent),  # propuestas por email (con Message-ID)
        "proposals_pending": int(proposals_pending),
        "approved_unsent": int(approved_unsent),          # aprobadas esperando envío (bloqueo visible)
        "uncertain": int(uncertain),                      # ambiguas: revisar Freelancer, NO reintentar
        "clients_contacted": int(contacted),
        "replies_received": int(replies),                 # respuestas WORKERIA vinculadas (label IMAP)
        "acceptances": int(accepts),
        "contracts_won": int(contracts),
        "jobs_completed": int(jobs_done) + int(orders_completed),
        "deliveries": int(deliveries),
        "collected_real_usd": round(float(collected.get("s", 0)), 2),
        "collected_real_count": int(collected.get("n", 0)),
        "collected_sandbox_usd": round(float(collected_sandbox.get("s", 0)), 2),
        "collected_sandbox_count": int(collected_sandbox.get("n", 0)),
        "pending_verification_usd": round(float(pending_usd.get("s", 0)), 2),
    }


def evidence(db, limit=5):
    """Evidencia externa verificable de lo enviado (bid ids / message-ids)."""
    return db.query(
        "SELECT p.id AS proposal_id, p.external_id, p.sent_at, o.source, o.title, o.url "
        "FROM proposals p LEFT JOIN opportunities o ON o.id = p.opportunity_id "
        "WHERE p.status='sent' AND COALESCE(p.external_id,'') != '' "
        "ORDER BY p.id DESC LIMIT ?", (int(limit),))


def blockers(config, db):
    """Bloqueos concretos por canal (lo que el panel muestra como freno real)."""
    from . import modes
    from .search import freelancer as fl
    from .emailer import is_configured as email_configured

    out = []
    if modes.is_paused(config):
        out.append({"channel": "general", "blocker": "modo PAUSADO — ninguna acción comercial se ejecuta"})
    plat = ((config or {}).get("platforms") or {}).get("freelancer") or {}
    bid_cfg = (config or {}).get("bidding") or {}
    if not plat.get("enabled"):
        out.append({"channel": "freelancer", "blocker": "platforms.freelancer.enabled=false — no se postula en plataformas"})
    elif not fl._token(config):
        out.append({"channel": "freelancer", "blocker": "sin token (platforms.freelancer.api_key o WORKER_FREELANCER_TOKEN)"})
    elif not bid_cfg.get("enabled"):
        out.append({"channel": "freelancer", "blocker": "bidding.enabled=false — postulación deshabilitada"})
    elif not bid_cfg.get("live"):
        out.append({"channel": "freelancer", "blocker": "bidding.live=false — solo dry-run; activá live=true cuando auditemos la primera puja"})
    elif plat.get("sandbox"):
        out.append({"channel": "freelancer", "blocker": "SANDBOX activo — las pujas NO llegan a clientes reales (platforms.freelancer.sandbox=false para producción)"})
    if not email_configured(config):
        out.append({"channel": "email", "blocker": "correo comercial no configurado — correr scripts/conectar-gmail.command"})
    unsent = db.query_one(
        "SELECT COUNT(*) c FROM proposals p JOIN opportunities o ON o.id = p.opportunity_id "
        "WHERE p.status='approved' AND COALESCE(p.external_id,'') = '' AND o.source='freelancer'")
    if unsent and int(unsent["c"]):
        out.append({"channel": "freelancer", "blocker": f"{int(unsent['c'])} propuesta(s) aprobada(s) SIN enviar — decidir en el panel"})
    unc = db.query_one("SELECT COUNT(*) c FROM proposals WHERE status='uncertain'")
    if unc and int(unc["c"]):
        out.append({"channel": "freelancer", "blocker": f"{int(unc['c'])} puja(s) AMBIGUA(S) — revisar Freelancer, NO reintentar"})
    return out
