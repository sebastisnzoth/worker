"""Servidor HTTP del panel de control WORKER (stdlib, sin dependencias).

- Panel estático en dashboard/
- API JSON en /api/*
- Webhooks autenticados: /webhooks/stripe  /webhooks/mercadopago
- Nunca ejecuta operaciones de retiro/transferencia.
"""
import json
import os
import re
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from datetime import datetime

from .config import load_config, save_local_config
from .db import Database
from .engine import Engine
from .agents import REGISTRY, AGENT_META
from .llm import FreeLLMClient
from .security import Guard, EMERGENCY_FILE
from . import payments as pay

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DASHBOARD = os.path.join(BASE, "dashboard")
DELIVERABLES = os.path.join(BASE, "data", "deliverables")

_AI_CACHE = {"at": 0.0, "data": None}
_AI_CACHE_TTL = 30.0


def _ai_light_cached(cfg, db):
    import time as _t
    from .security import Guard as _G
    from .llm import FreeLLMClient as _C
    now = _t.time()
    if _AI_CACHE["data"] is not None and (now - _AI_CACHE["at"]) < _AI_CACHE_TTL:
        return _AI_CACHE["data"]
    try:
        ai = _C(cfg, db=db, guard=_G(cfg, db)).diagnose()
        light = {k: ai.get(k) for k in ("base_url", "reachable", "authenticated",
                                        "models", "free_models", "selected_model",
                                        "errors", "hint")}
    except Exception as e:
        light = {"base_url": cfg.get("freellmapi", {}).get("base_url"),
                 "reachable": False, "errors": [str(e)],
                 "hint": "Diagnóstico falló; ver docs/INSTALACION.md"}
    _AI_CACHE["at"] = now
    _AI_CACHE["data"] = light
    return light


class Handler(SimpleHTTPRequestHandler):
    server_version = "WORKER/1.0"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DASHBOARD, **kwargs)

    def log_message(self, fmt, *args):
        pass

    # ------------------------------------------------------------ infra
    @property
    def db(self):
        return self.server.db

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        return self.rfile.read(length) if length else b""

    def _error(self, msg, status=400):
        self._json({"ok": False, "error": msg}, status=status)

    # ------------------------------------------------------------ GET
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path == "/api/state":
            return self._json(self._state())
        if path == "/api/llm/diagnose":
            client = FreeLLMClient(load_config(), db=self.db, guard=Guard(load_config(), self.db))
            return self._json(client.diagnose())
        if path == "/api/metrics":
            return self._json(self._metrics())
        if path.startswith("/api/deliverable/"):
            name = os.path.basename(path.split("/", 3)[-1])
            full = os.path.join(DELIVERABLES, name)
            if os.path.isfile(full):
                with open(full, "r", encoding="utf-8", errors="replace") as f:
                    return self._json({"name": name, "content": f.read()})
            return self._error("entregable no encontrado", 404)
        if path in ("/", "/index.html"):
            self.path = "/index.html"
        return super().do_GET()

    # ------------------------------------------------------------ POST
    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        raw = self._read_body()
        try:
            data = json.loads(raw.decode("utf-8")) if raw else {}
        except json.JSONDecodeError:
            data = {}

        # --- Webhooks autenticados (cuerpo crudo) ---
        if path == "/webhooks/stripe":
            return self._stripe_webhook(raw, dict(self.headers))
        if path == "/webhooks/mercadopago":
            return self._mercadopago_webhook(raw, parsed, dict(self.headers))

        # --- Ciclo autónomo ---
        if path == "/api/run":
            engine = Engine(db=self.db)
            try:
                result = engine.run_cycle()
                self.db.activity("ENGINE", "Ciclo ejecutado desde el panel", "info")
                return self._json({"ok": True, "steps": len(result.get("steps", [])),
                                   "finance": result.get("finance")})
            except Exception as e:
                return self._error(f"ciclo falló: {e}", 500)

        # --- Parada de emergencia ---
        if path == "/api/emergency/stop":
            Guard.trip_emergency("botón de emergencia del panel")
            self.db.activity("GUARDIAN", "PARADA DE EMERGENCIA activada desde el panel", "error")
            return self._json({"ok": True, "emergency_stop": True})
        if path == "/api/emergency/release":
            Guard.release_emergency()
            self.db.activity("GUARDIAN", "Parada de emergencia liberada", "warn")
            return self._json({"ok": True, "emergency_stop": False})

        # --- Autorizaciones pendientes ---
        m = re.match(r"^/api/authorization/(\d+)/(approve|reject)$", path)
        if m:
            auth_id, decision = int(m.group(1)), m.group(2)
            status = "approved" if decision == "approve" else "rejected"
            self.db.execute(
                "UPDATE authorizations SET status=?, decided_at=datetime('now') WHERE id=?",
                (status, auth_id))
            self.db.activity("GUARDIAN", f"Autorización #{auth_id} {status}", "info")
            return self._json({"ok": True, "status": status})

        # --- Flujo comercial: propuesta → contrato → cliente ---
        m = re.match(r"^/api/proposal/(\d+)/(approve|sent|accept|reject)$", path)
        if m:
            return self._proposal_action(int(m.group(1)), m.group(2), data)

        # --- Ingresos manuales ---
        if path == "/api/earning":
            amount = float(data.get("amount_usd", 0) or 0)
            if amount <= 0:
                return self._error("monto inválido")
            from .agents.finance import FinanceAgent
            from .security import Guard as _G
            from .llm import FreeLLMClient as _C
            from .memory import Memory
            cfg = load_config()
            fa = FinanceAgent(self.db, Memory(self.db), _C(cfg, db=self.db), _G(cfg, self.db), cfg)
            verified = bool(data.get("verified", False))
            fa.run({"op": "record_income", "amount_usd": amount,
                    "platform": data.get("platform", "manual"),
                    "description": data.get("description", "Cobro registrado desde el panel"),
                    "external_id": data.get("external_id") or f"manual-{int(time.time()*1000)}",
                    "verified": verified})
            return self._json({"ok": True, "verified": verified})

        # --- Conexión IA: guardar clave en config.local.json (nunca en git) ---
        if path == "/api/llm/connect":
            key = str(data.get("api_key", "")).strip()
            if not key:
                return self._error("api_key requerido")
            save_local_config({"freellmapi": {"api_key": key}})
            self.db.activity("GUARDIAN", "Clave de FreeLLMAPI guardada en config.local.json (local, no versionada)")
            return self._json({"ok": True})

        return self._error("ruta no encontrada", 404)

    # --------------------------------------------------- flujos internos
    def _proposal_action(self, proposal_id, action, data):
        prop = self.db.query_one("SELECT * FROM proposals WHERE id=?", (proposal_id,))
        if not prop:
            return self._error("propuesta no encontrada", 404)
        mapping = {"approve": "approved", "sent": "sent",
                   "reject": "rejected", "accept": "accepted"}
        self.db.execute("UPDATE proposals SET status=? WHERE id=?", (mapping[action], proposal_id))

        if action == "accept":
            opp = self.db.query_one("SELECT * FROM opportunities WHERE id=?",
                                    (prop.get("opportunity_id"),))
            if opp:
                client_name = opp.get("client_name") or f"Cliente {opp['source']}#{opp['id']}"
                self.db.execute(
                    "INSERT OR IGNORE INTO clients(name, platform, contact) VALUES (?,?,?)",
                    (client_name, opp["source"], opp.get("url")))
                client = self.db.query_one(
                    "SELECT id FROM clients WHERE name=? AND platform=?", (client_name, opp["source"]))
                amount = float(opp.get("budget_usd") or 0)
                self.db.execute(
                    "INSERT INTO contracts(client_id, opportunity_id, amount_usd, title) VALUES (?,?,?,?)",
                    (client["id"], opp["id"], amount, opp.get("title")))
                self.db.execute("UPDATE opportunities SET status='won' WHERE id=?", (opp["id"],))
                self.db.activity("SALES",
                                 f"CONTRATO GANADO: {opp.get('title')} — USD {amount}", "success")
        self.db.activity("SALES", f"Propuesta #{proposal_id} → {mapping[action]}")
        return self._json({"ok": True, "status": mapping[action]})

    def _stripe_webhook(self, raw, headers):
        cfg = load_config()
        secret = (((cfg.get("payments") or {}).get("stripe") or {}).get("webhook_secret") or "")
        sig = headers.get("Stripe-Signature") or headers.get("stripe-signature") or ""
        if not pay.stripe_verify_webhook(raw, sig, secret):
            self.db.activity("FINANCE", "Webhook Stripe RECHAZADO: firma inválida", "error")
            return self._error("firma inválida", 400)
        event = json.loads(raw.decode("utf-8"))
        event_id = event.get("id")
        if not pay.record_webhook_event(self.db, "stripe", event_id,
                                        event.get("type"), event):
            return self._json({"ok": True, "duplicate": True})
        if event.get("type") == "checkout.session.completed":
            obj = (event.get("data") or {}).get("object") or {}
            amount = (obj.get("amount_total") or 0) / 100.0
            if amount > 0:
                pay.record_income(self.db, "stripe", event_id, amount,
                                  platform="stripe",
                                  description=f"Stripe checkout {obj.get('id', '')}",
                                  verified=True)
        return self._json({"ok": True})

    def _mercadopago_webhook(self, raw, parsed, headers):
        cfg = load_config()
        secret = (((cfg.get("payments") or {}).get("mercadopago") or {}).get("webhook_secret") or "")
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        sig = headers.get("X-Signature") or headers.get("x-signature") or ""
        req_id = headers.get("X-Request-Id") or headers.get("x-request-id") or ""
        if not pay.mercadopago_verify_webhook(qs, sig, req_id, secret):
            self.db.activity("FINANCE", "Webhook Mercado Pago RECHAZADO: firma inválida", "error")
            return self._error("firma inválida", 400)
        event = json.loads(raw.decode("utf-8") or "{}")
        event_id = str(event.get("id") or qs.get("data.id") or f"mp-{int(time.time())}")
        if not pay.record_webhook_event(self.db, "mercadopago", event_id,
                                        event.get("type"), event):
            return self._json({"ok": True, "duplicate": True})
        # WORKER verifica el pago contra la API antes de darlo por cobrado
        token = (((cfg.get("payments") or {}).get("mercadopago") or {}).get("access_token") or "")
        data_id = qs.get("data.id") or (event.get("data") or {}).get("id")
        if token and data_id:
            from .payments import _http_json
            status, mp = _http_json(f"https://api.mercadopago.com/v1/payments/{data_id}",
                                    headers={"Authorization": f"Bearer {token}"})
            if status == 200 and mp.get("status") == "approved":
                amount_brl = float(mp.get("transaction_amount") or 0)
                fee_brl = float((mp.get("transaction_details") or {}).get("total_paid_amount") or 0)
                fee_brl = max(0.0, fee_brl - amount_brl)
                from .rates import get_rates
                r = get_rates()
                usd = amount_brl / r["BRL"] if r["BRL"] else 0
                fee_usd = fee_brl / r["BRL"] if r["BRL"] else 0
                pay.record_income(self.db, "mercadopago", event_id, usd,
                                  fee_usd=fee_usd,
                                  platform="mercadopago_pix",
                                  description="Mercado Pago Pix aprobado", verified=True)
        return self._json({"ok": True})

    # ------------------------------------------------------------ estado
    def _metrics(self):
        activity = self.db.query("SELECT agent, level, COUNT(*) c FROM activity "
                                 "WHERE created_at > datetime('now','-1 day') GROUP BY agent")
        return {"activity_by_agent_24h": activity,
                "llm_usage": self.db.query(
                    "SELECT model, SUM(prompt_tokens) pt, SUM(completion_tokens) ct, SUM(calls) calls "
                    "FROM llm_usage GROUP BY model ORDER BY calls DESC LIMIT 10")}

    def _state(self):
        cfg = load_config()
        from .agents.finance import FinanceAgent
        from .memory import Memory
        from .llm import FreeLLMClient as _C
        fin = FinanceAgent(self.db, Memory(self.db), _C(cfg, db=self.db),
                           Guard(cfg, self.db), cfg).summary()
        # Agentes: última actividad real
        last = {r["agent"]: r for r in self.db.query(
            "SELECT agent, MAX(id) mid FROM activity GROUP BY agent")}
        last_detail = {}
        for name, row in last.items():
            d = self.db.query_one("SELECT level, message, created_at FROM activity WHERE id=?",
                                  (row["mid"],))
            last_detail[name] = d or {}
        agents = [{"name": name, "role": role,
                   "last": last_detail.get(name, {}),
                   "status": ("error" if last_detail.get(name, {}).get("level") == "error"
                              else "warn" if last_detail.get(name, {}).get("level") == "warn"
                              else "ok" if name in last_detail else "idle")}
                  for name, role in AGENT_META]
        proposals = self.db.query(
            "SELECT p.*, o.title opportunity_title, o.url opportunity_url, o.source "
            "FROM proposals p LEFT JOIN opportunities o ON o.id = p.opportunity_id "
            "ORDER BY p.id DESC LIMIT 25")
        opportunities = self.db.query(
            "SELECT * FROM opportunities ORDER BY found_at DESC LIMIT 25")
        authorizations = self.db.query(
            "SELECT * FROM authorizations WHERE status='pending' ORDER BY id DESC LIMIT 10")
        activity = self.db.query(
            "SELECT agent, level, message, created_at FROM activity ORDER BY id DESC LIMIT 30")
        contracts = self.db.query(
            "SELECT c.*, cl.name client_name FROM contracts c "
            "LEFT JOIN clients cl ON cl.id = c.client_id ORDER BY c.id DESC LIMIT 15")
        clients = self.db.query("SELECT * FROM clients ORDER BY id DESC LIMIT 15")
        ledger = self.db.query(
            "SELECT * FROM ledger ORDER BY id DESC LIMIT 15")
        deliverables = []
        if os.path.isdir(DELIVERABLES):
            for f in sorted(os.listdir(DELIVERABLES), reverse=True)[:15]:
                if f.startswith("."):
                    continue
                full = os.path.join(DELIVERABLES, f)
                deliverables.append({"name": f, "size": os.path.getsize(full),
                                     "modified": datetime.fromtimestamp(os.path.getmtime(full)).isoformat(timespec="seconds")})
        llm_client = FreeLLMClient(cfg, db=self.db, guard=Guard(cfg, self.db))
        ai_light = _ai_light_cached(cfg, self.db)
        sources_memory = Memory(self.db).recall("scout", "last_run", {})
        return {
            "version": "1.0.0",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "emergency_stop": os.path.exists(EMERGENCY_FILE),
            "budget": {"max_usd": cfg.get("budget_max_usd", 0),
                       "note": "Presupuesto inicial USD 0 — gasto real requiere autorización"},
            "limits": {"llm_calls_per_hour": cfg.get("llm_calls_per_hour"),
                       "max_tasks_per_cycle": cfg.get("max_tasks_per_cycle"),
                       "cycle_sleep_seconds": cfg.get("cycle_sleep_seconds")},
            "ai": ai_light,
            "agents": agents,
            "finance": fin,
            "opportunities": opportunities,
            "sources": sources_memory,
            "proposals": proposals,
            "clients": clients,
            "contracts": contracts,
            "ledger": ledger,
            "authorizations": authorizations,
            "activity": activity,
            "deliverables": deliverables,
            "config": {"goal_usd": cfg.get("monthly_goal_usd"),
                       "skills": cfg.get("skills"),
                       "platforms": {k: {"enabled": v.get("enabled", False)}
                                     for k, v in (cfg.get("platforms") or {}).items()}},
        }


def make_server(port=8000):
    db = Database()
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.db = db
    return server


def main(port=8000):
    server = make_server(port)
    print(f"WORKER panel: http://0.0.0.0:{port}")
    server.serve_forever()
