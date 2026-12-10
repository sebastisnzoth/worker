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
    print(f"WORKER v1.0.0 — Meta USD {fin['goal_usd']}/mes")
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
    sub.add_parser("agents", help="Lista los 11 agentes").set_defaults(func=cmd_agents)
    p = sub.add_parser("emergency", help="stop|release")
    p.add_argument("action", choices=["stop", "release"])
    p.set_defaults(func=cmd_emergency)
    p = sub.add_parser("serve", help="Panel de control")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
