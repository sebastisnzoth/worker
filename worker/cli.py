"""CLI de WORKER: ciclo único, demonio, búsqueda, diagnóstico, emergencia."""
import argparse
import json
import sys

from .config import load_config
from .db import Database
from .engine import Engine
from .security import Guard
from .llm import FreeLLMClient
from .agents import REGISTRY
from .rates import get_rates
from . import search


def cmd_status(_args):
    from .agents.finance import FinanceAgent
    from .memory import Memory
    db = Database()
    cfg = load_config()
    fin = FinanceAgent(db, Memory(db), FreeLLMClient(cfg, db=db), Guard(cfg, db), cfg).summary()
    print(f"WORKER v1.2.3 — Meta USD {fin['goal_usd']}/mes")
    print(f"Ingresos: USD {fin['income_usd']} (verificados: USD {fin['verified_income_usd']}) "
          f"→ BRL {fin['income_brl']} / ARS {fin['income_ars']}")
    print(f"Progreso: {fin['progress_pct']}% — faltan USD {fin['remaining_usd']}")
    print(f"Parada de emergencia: {'ACTIVA' if Guard.emergency_active() else 'no'}")
    return 0


def cmd_run(args):
    engine = Engine()
    result = engine.run_cycle()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_daemon(args):
    engine = Engine()
    engine.run_forever(max_cycles=args.max_cycles)
    return 0


def cmd_search(_args):
    cfg = load_config()
    opps, errors, consulted = search.run_search(cfg)
    print(f"Fuentes consultadas: {', '.join(consulted)}")
    print(f"Oportunidades halladas: {len(opps)}")
    for o in opps[:20]:
        budget = o.get("budget_raw") or "s/d"
        print(f"  [{o['source']}] {budget:>12} — {o['title'][:80]}\n      {o['url']}")
    for e in errors:
        print(f"  ERROR {e['source']}: {e['error']}")
    return 0


def cmd_diagnose(_args):
    cfg = load_config()
    db = Database()
    guard = Guard(cfg, db)
    client = FreeLLMClient(cfg, db=db, guard=guard)
    report = client.diagnose()
    print("=== Diagnóstico IA (FreeLLMAPI) ===")
    print(f"Endpoint:        {report['base_url']}")
    print(f"Alcanzable:      {'sí' if report['reachable'] else 'NO'}")
    print(f"Autenticado:     {'sí' if report['authenticated'] else 'no (sin clave o inválida)'}")
    print(f"Modelos:         {len(report['models'])} detectados")
    for m in report["models"]:
        tag = " (GRATIS)" if m in report["free_models"] else " (de pago/desconocido)"
        print(f"   - {m}{tag}")
    print(f"Modelo elegido:  {report.get('selected_model') or 'ninguno'}")
    for err in report.get("errors", []):
        print(f"Error:           {err}")
    if report.get("hint"):
        print(f"Ayuda:           {report['hint']}")
    print("\n=== Cotizaciones ===")
    rates = get_rates(force_refresh=True)
    print(f"USD → BRL {rates['BRL']:.4f} | USD → ARS {rates['ARS']:.4f}")
    print(f"Fuente: {rates['source']} | fecha {rates['date']} | verificado: {rates.get('verified')}")
    print("\n=== Guardas ===")
    print(f"Presupuesto máx: USD {cfg.get('budget_max_usd', 0)} | emergencia: "
          f"{'ACTIVA' if Guard.emergency_active() else 'no'}")
    return 0


def cmd_agents(_args):
    for name, cls in REGISTRY.items():
        print(f"  {name:<10} {cls.role}")
    return 0


def cmd_emergency(args):
    if args.action == "stop":
        Guard.trip_emergency("CLI")
        print("Parada de emergencia ACTIVADA. WORKER no ejecutará acciones.")
    else:
        Guard.release_emergency()
        print("Parada de emergencia liberada.")
    return 0


def cmd_reconcile(_args):
    from .payment_poller import poll_once
    from . import orders as orders_mod
    cfg = load_config()
    db = Database()
    out = poll_once(cfg, db)
    print(json.dumps({"poll": out, "reconciliation": orders_mod.reconciliation(db)},
                     ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_cloud_orders(_args):
    from .cloud_orders import import_pending, is_configured
    cfg = load_config()
    db = Database()
    if not is_configured(cfg):
        print("Portal HTTPS no configurado. Habilitá cloud_orders en config.local.json "
              "(supabase_url + secret_key). Ver docs/PORTAL.md.")
        return 1
    print(json.dumps(import_pending(cfg, db), ensure_ascii=False, indent=2))
    return 0


def cmd_mode(args):
    from .config import save_local_config
    from . import modes
    if not args.target:
        cfg = load_config()
        print(json.dumps(modes.describe(cfg), ensure_ascii=False, indent=2))
        return 0
    target = args.target.lower()
    if target not in modes.MODES:
        print(f"modo inválido: {target} (válidos: {', '.join(modes.MODES)})")
        return 2
    save_local_config({"operation_mode": target})
    print(f"Modo operativo → {target} (guardado en config.local.json)")
    return 0


def cmd_bid(args):
    from . import bidding
    cfg = load_config()
    db = Database()
    if args.proposal_id:
        prop = db.query_one("SELECT * FROM proposals WHERE id=?", (args.proposal_id,))
    else:
        prop = db.query_one("SELECT * FROM proposals WHERE opportunity_id=? ORDER BY id DESC LIMIT 1",
                            (args.opportunity_id,))
    if not prop:
        print("No hay propuesta para esa oportunidad. Generá una con el flujo normal primero.")
        return 1
    opp = db.query_one("SELECT * FROM opportunities WHERE id=?", (args.opportunity_id,))
    amount = args.amount if args.amount is not None else float((opp or {}).get("budget_usd") or 0)
    out = bidding.place_bid(cfg, db, args.opportunity_id, prop["text"], amount,
                            period_days=cfg.get("bidding", {}).get("period_days", 7),
                            milestone_percentage=cfg.get("bidding", {}).get("milestone_percentage", 50),
                            proposal_id=prop["id"] if args.proposal_id else None)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


def cmd_followups(_args):
    from .followup import due_followups, pending_count
    db = Database()
    print(f"Seguimientos pendientes: {pending_count(db)}")
    for item in due_followups(db, limit=20):
        print(f"  #{item['id']} {item['email']} campaña={item['campaign']} "
              f"intentos={item['attempts']} próximo={item['next_at']}")
    return 0


def cmd_activate(args):
    from . import activate as activate_mod
    cfg = load_config()
    db = Database()
    if args.check_only:
        out = activate_mod.readiness(cfg, db)
    else:
        out = activate_mod.activate(cfg, db)
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return 0 if out.get("ready", out.get("ok")) else 1


def cmd_captacion(args):
    from .leads_outreach import process_new_leads, pending_leads
    cfg = load_config()
    db = Database()
    if args.check_only:
        items = pending_leads(db, limit=args.limit)
        print(f"Leads OSM con email listos para outreach (sin contacto en 30 días): {len(items)}")
        for lead in items:
            print(f"  #{lead['id']} {lead['name']} <{lead['email']}> ciudad={lead.get('city') or '-'}")
        return 0
    out = process_new_leads(cfg, db, limit=args.limit)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_enviar_propuesta(args):
    from . import proposals
    cfg = load_config()
    db = Database()
    out = proposals.send_approved(cfg, db, args.proposal_id, args.email.strip())
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("status") == "sent" or out.get("ok") else 1


def cmd_funnel(_args):
    from .funnel import counts, evidence, blockers
    cfg = load_config()
    db = Database()
    print(json.dumps({"funnel": counts(db), "evidence": evidence(db),
                      "blockers": blockers(cfg, db)}, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_serve(args):
    from .server import main as serve_main
    serve_main(port=args.port)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="worker", description="WORKER — sistema autónomo")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Resumen de progreso").set_defaults(func=cmd_status)
    sub.add_parser("run", help="Un ciclo buscar→evaluar→proponer").set_defaults(func=cmd_run)
    p = sub.add_parser("daemon", help="Corre en bucle hasta parada de emergencia")
    p.add_argument("--max-cycles", type=int, default=None)
    p.set_defaults(func=cmd_daemon)
    sub.add_parser("search", help="Solo búsqueda de oportunidades reales").set_defaults(func=cmd_search)
    sub.add_parser("diagnose", help="Diagnóstico de IA, cotizaciones y guardas").set_defaults(func=cmd_diagnose)
    sub.add_parser("agents", help="Lista los 14 agentes").set_defaults(func=cmd_agents)
    p = sub.add_parser("emergency", help="stop|release")
    p.add_argument("action", choices=["stop", "release"])
    p.set_defaults(func=cmd_emergency)
    sub.add_parser("reconcile", help="Sondeo local de PayPal/Stripe/MP: confirma pagos reales/sandbox").set_defaults(func=cmd_reconcile)
    sub.add_parser("cloud-orders", help="Importa pedidos pendientes del portal HTTPS (Supabase)").set_defaults(func=cmd_cloud_orders)
    p = sub.add_parser("mode", help="Ver o cambiar modo operativo: supervised|autonomous|paused")
    p.add_argument("target", nargs="?", default=None)
    p.set_defaults(func=cmd_mode)
    p = sub.add_parser("bid", help="Postula (Freelancer) una propuesta existente; dry-run salvo bidding.live=true")
    p.add_argument("opportunity_id", type=int)
    p.add_argument("--amount", type=float, default=None)
    p.add_argument("--proposal-id", type=int, default=None,
                   help="Actualiza esta propuesta aprobada en vez de crear una fila nueva")
    p.set_defaults(func=cmd_bid)
    sub.add_parser("funnel", help="Funnel comercial REAL con evidencia externa (postulaciones, respuestas, contratos, cobros)").set_defaults(func=cmd_funnel)
    sub.add_parser("followups", help="Seguimientos comerciales pendientes").set_defaults(func=cmd_followups)
    p = sub.add_parser("activate", help="ACTIVAR operación comercial: verifica requisitos y ejecuta el circuito")
    p.add_argument("--check", dest="check_only", action="store_true",
                   help="Solo verifica requisitos, no ejecuta nada")
    p.set_defaults(func=cmd_activate)
    p = sub.add_parser("captacion", help="Outreach 1:1 a leads OSM con email real (tope diario, sin duplicados)")
    p.add_argument("--check", dest="check_only", action="store_true",
                   help="Solo lista quién sería contactado, no envía")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(func=cmd_captacion)
    p = sub.add_parser("enviar-propuesta", help="Envía una propuesta APROBADA al correo del cliente (Message-ID + etiqueta WORKERIA)")
    p.add_argument("proposal_id", type=int)
    p.add_argument("email")
    p.set_defaults(func=cmd_enviar_propuesta)
    p = sub.add_parser("serve", help="Panel de control")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
