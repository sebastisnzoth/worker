"""ACTIVAR OPERACIÓN COMERCIAL — verificación de requisitos + ejecución bajo políticas.

El botón del panel no "activa" nada por sí mismo: primero VERIFICA (readiness)
y solo si no hay bloqueos ejecuta un ciclo real del motor (buscar → evaluar →
proponer → cobrar sondeos → seguimientos) bajo el modo operativo elegido.
Contratos, gastos y precios bajo el piso NUNCA se ejecutan sin aprobación humana.
"""
from . import payments, modes
from .security import Guard
from .emailer import is_configured as email_configured


def readiness(config, db):
    blockers, warnings, notes = [], [], []

    if Guard.emergency_active():
        blockers.append("PARADA DE EMERGENCIA activa — liberala desde el panel para operar.")

    mode = modes.get_mode(config)
    if mode == "paused":
        blockers.append("Modo PAUSADO: cambiá a Supervisado o Autónomo en el panel.")
    elif mode == "supervised":
        notes.append("Modo Supervisado: las propuestas y acciones sensibles esperan tu aprobación.")
    else:
        notes.append("Modo Autónomo bajo políticas: postula sin costo, envía dentro del cupo diario; "
                     "contratos/gastos/precios bajo el piso siguen requiriendo tu aprobación.")

    # Al menos un proveedor de cobro habilitado (PayPal es el principal)
    pay_ok = [p for p in ("paypal", "stripe", "mercadopago")
              if payments.provider_enabled(config, p)]
    if not pay_ok:
        blockers.append("Sin proveedor de cobro habilitado. Configurá PayPal (principal) con "
                        "scripts/pagos.command — no se puede cobrar ni verificar anticipos.")
    else:
        notes.append(f"Cobro: {', '.join(pay_ok)} habilitado(s).")
        if payments.paypal_is_sandbox(config) and "paypal" in pay_ok:
            notes.append("PayPal en SANDBOX — la captura se verifica con dinero de prueba. "
                         "Producción solo con payments.paypal.production_approved=true tras verificar captura.")

    if email_configured(config):
        cap = int(((config or {}).get("email") or {}).get("daily_cap", 10))
        auto = bool(((config or {}).get("email") or {}).get("auto_send"))
        notes.append(f"Email comercial configurado (tope {cap}/día; auto_send={'sí' if auto else 'no — aprobás cada envío'}).")
        notes.append("MAILER opera SOLO en la etiqueta IMAP 'WORKERIA' (envío + respuestas) — tu correo personal no se lee ni se toca.")
    else:
        warnings.append("Email comercial NO configurado — MAILER solo genera borradores (dry-run). "
                        "Conectalo con scripts/conectar-gmail.command.")
    leads_email = db.query_one(
        "SELECT COUNT(*) c FROM leads WHERE status='new' AND COALESCE(email,'') != ''")
    notes.append(f"Captación directa: {int(leads_email['c']) if leads_email else 0} leads con email real (OSM) listos para outreach 1:1.")

    ll = (config or {}).get("freellmapi") or {}
    if ll.get("base_url"):
        notes.append(f"IA local configurada ({ll.get('base_url')}) — verificación en diagnóstico.")
    else:
        warnings.append("FreeLLMAPI no configurado — propuestas usarán plantillas marcadas.")

    from .search import freelancer as fl
    from .bidding import approved_unsent, bids_today
    freela = ((config or {}).get("platforms") or {}).get("freelancer") or {}
    bid_cfg = (config or {}).get("bidding") or {}
    if freela.get("enabled") and fl._token(config):
        env = "SANDBOX (freelancer-sandbox.com — no llega a clientes)" if freela.get("sandbox") else "PRODUCCIÓN"
        live = "live" if bid_cfg.get("live") else "DRY-RUN (bidding.live=false)"
        notes.append(f"Freelancer habilitado con token — entorno {env}, modo {live}, {bids_today(db)} pujas hoy (tope {bid_cfg.get('daily_cap', 5)}/día).")
    else:
        warnings.append("Freelancer sin token — no se postulará en plataformas (solo captación directa). "
                        "Token: https://accounts.freelancer.com/settings/develop")
    unsent = len(approved_unsent(db, limit=50))
    if unsent:
        warnings.append(f"{unsent} propuesta(s) aprobada(s) SIN enviar — requiere tu decisión (panel o agent.py bid).")

    opp = db.query_one("SELECT COUNT(*) c FROM opportunities WHERE status IN ('new','scored')")
    new_opps = int(opp["c"]) if opp else 0
    notes.append(f"Oportunidades en bandeja: {new_opps} (new/scored).")

    pending_props = db.query_one("SELECT COUNT(*) c FROM proposals WHERE status='pending_approval'")
    pending_neg = db.query_one("SELECT COUNT(*) c FROM negotiations WHERE status='pending_approval'")
    pending_auth = db.query_one("SELECT COUNT(*) c FROM authorizations WHERE status='pending'")
    pending_total = sum(int(x["c"]) for x in (pending_props, pending_neg, pending_auth) if x)

    return {"ready": not blockers, "mode": mode,
            "blockers": blockers, "warnings": warnings, "notes": notes,
            "opportunities_pending": new_opps,
            "pending_approvals": pending_total}


def activate(config, db, engine=None):
    """Ejecuta el circuito comercial si no hay bloqueos. Sin camino alternativo:
    si falta un requisito, no se hace nada y se dice exactamente qué falta."""
    ready = readiness(config, db)
    if not ready["ready"]:
        db.activity("ACTIVATE", "Operación comercial NO activada: " + "; ".join(ready["blockers"]), "warn")
        return {"ok": False, "activated": False, **ready}
    if engine is None:
        from .engine import Engine
        engine = Engine(config=config, db=db)
    try:
        cycle = engine.run_cycle()
    except Exception as e:
        db.activity("ACTIVATE", f"Activación falló en el ciclo: {e}", "error")
        return {"ok": False, "activated": False, "error": str(e)[:300], **ready}
    out = {"ok": True, "activated": True, "mode": ready["mode"],
           "steps": len(cycle.get("steps", [])),
           "payment_poll": cycle.get("payment_poll"),
           "followups": cycle.get("followups"),
           "finance": cycle.get("finance"),
           "pending_approvals": ready["pending_approvals"],
           "notes": ready["notes"] + [f"Ciclo ejecutado ({len(cycle.get('steps', []))} pasos). "
                                        "Las propuestas y acciones fuera de política esperan tu aprobación."]}
    db.activity("ACTIVATE", f"Operación comercial activada — ciclo ejecutado ({out['steps']} pasos)",
                "success")
    return out
