"""Servidor HTTP del panel de control WORKER (stdlib, sin dependencias).

- Panel estático en dashboard/
- API JSON en /api/*
- Webhooks autenticados: /webhooks/stripe  /webhooks/mercadopago
- Nunca ejecuta operaciones de retiro/transferencia.
"""
from . import __version__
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
from .catalog import public_list
from . import modes
from . import orders as orders_mod
from . import activate as activate_mod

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

    def _deliver(self, token):
        """Enlace privado de entrega /deliver/<token> (evidencia de entrega efectiva)."""
        if not token:
            return self._error("token requerido", 400)
        row = self.db.query_one("SELECT * FROM deliveries WHERE token=?", (token,))
        if not row:
            self.db.activity("DELIVERY", f"Enlace de entrega inválido usado: {token[:16]}…", "warn")
            return self._error("enlace inválido", 404)
        full = os.path.realpath(row.get("path") or "")
        base = os.path.realpath(os.path.join(DELIVERABLES))
        if not full.startswith(base + os.sep) or not os.path.isfile(full):
            return self._error("archivo de entrega no disponible", 404)
        with open(full, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(full)}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.db.activity("DELIVERY", f"Descarga del entregable {os.path.basename(full)} vía enlace privado")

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
        if path == "/api/mode":
            cfg = load_config()
            return self._json(modes.describe(cfg))
        if path == "/api/activate":
            return self._json(activate_mod.readiness(load_config(), self.db))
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
        if path == "/api/catalog":
            return self._json(public_list())
        if path == "/portal":
            self.path = "/portal.html"
            return super().do_GET()
        if path.startswith("/deliver/"):
            return self._deliver(path.split("/deliver/", 1)[1].strip("/"))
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

        # --- Portal público: crear pedido ---
        if path == "/api/portal/order":
            try:
                cfg = load_config()
                order = orders_mod.create_order(
                    self.db,
                    service_key=str(data.get("service_key", ""))[:64],
                    client_name=str(data.get("client_name", ""))[:120],
                    client_email=str(data.get("client_email", ""))[:160],
                    lang=str(data.get("lang", "es"))[:8],
                    notes=str(data.get("notes", ""))[:2000],
                    deposit_pct=0.5)
                request = orders_mod.create_deposit_request(cfg, self.db, order)
                self.db.activity("ORDERS", f"Pedido {order['public_id']} creado desde el portal ({order['service_key']}, USD {order['amount_usd']})")
                return self._json({"ok": True, "order": order["public_id"],
                                   "amount_usd": order["amount_usd"],
                                   "deposit": orders_mod.deposit_amount(order),
                                   "payment": request})
            except ValueError as e:
                return self._error(str(e), 400)
            except Exception as e:
                self.db.activity("ORDERS", f"Error creando pedido: {e}", "error")
                return self._error(f"no se pudo crear el pedido: {e}", 500)

        # --- Avance manual de un pedido (con evidencia) ---
        m = re.match(r"^/api/order/(\d+)/advance$", path)
        if m:
            order_id = int(m.group(1))
            target = str(data.get("to", ""))
            try:
                updated = orders_mod.transition(self.db, order_id, target, note=data.get("note", "avance manual"))
                balance_req = None
                if target == "awaiting_balance":
                    try:
                        cfg = load_config()
                        balance_req = orders_mod.create_balance_request(cfg, self.db, updated)
                        self.db.activity("ORDERS",
                                         f"Saldo solicitado para {updated['public_id']}: USD {orders_mod.balance_amount(updated)}")
                    except Exception as e:
                        self.db.activity("ORDERS", f"No se pudo generar solicitud de saldo: {e}", "warn")
                        balance_req = {"provider": None, "instructions": f"Saldo a cobrar: error al generar link ({e})"}
                return self._json({"ok": True, "order": updated["public_id"], "status": updated["status"],
                                   "balance_request": balance_req})
            except ValueError as e:
                return self._error(str(e), 400)

        # --- Confirmar pago recibido fuera del sistema (anticipo/saldo) ---
        m = re.match(r"^/api/order/(\d+)/confirm-payment$", path)
        if m:
            order_id = int(m.group(1))
            kind = str(data.get("kind", "deposit"))
            order = self.db.query_one("SELECT * FROM orders WHERE id=?", (order_id,))
            if not order:
                return self._error("pedido no encontrado", 404)
            amount = orders_mod.deposit_amount(order) if kind == "deposit" else orders_mod.balance_amount(order)
            from .payments import record_income
            record_income(self.db, data.get("provider", "manual"),
                          f"manual-order-{order['public_id']}-{kind}-{int(time.time())}",
                          amount, platform=data.get("provider", "manual"),
                          description=f"{'Anticipo' if kind == 'deposit' else 'Saldo'} pedido {order['public_id']}",
                          verified=True, sandbox=bool(data.get("sandbox", False)))
            out = orders_mod.handle_payment_confirmed(self.db, order["public_id"],
                                                      f"manual-{kind}-{int(time.time())}", kind)
            return self._json(out)

        # --- ACTIVAR OPERACIÓN COMERCIAL: verifica requisitos y ejecuta el circuito ---
        if path == "/api/activate":
            cfg = load_config()
            out = activate_mod.activate(cfg, self.db)
            return self._json(out, status=200 if out.get("ok") else 409)

        # --- Modo operativo: supervised|autonomous|paused ---
        if path == "/api/mode":
            target = str(data.get("mode", "")).lower()
            if target not in modes.MODES:
                return self._error(f"modo inválido: {target} (supervised|autonomous|paused)", 400)
            save_local_config({"operation_mode": target})
            self.db.activity("GUARDIAN", f"Modo operativo → {target} (desde el panel)", "warn")
            return self._json({"ok": True, "mode": target})

        # --- Postular (Freelancer) a una oportunidad concreta ---
        m = re.match(r"^/api/bid/(\d+)$", path)
        if m:
            opportunity_id = int(m.group(1))
            from . import bidding
            cfg = load_config()
            prop = self.db.query_one(
                "SELECT * FROM proposals WHERE opportunity_id=? ORDER BY id DESC LIMIT 1",
                (opportunity_id,))
            if not prop:
                return self._error("no hay propuesta para esa oportunidad (SALES primero)", 400)
            opp = self.db.query_one("SELECT * FROM opportunities WHERE id=?", (opportunity_id,))
            amount = float(data.get("amount_usd", opp.get("budget_usd") or 0) or 0)
            out = bidding.place_bid(cfg, self.db, opportunity_id, prop["text"], amount,
                                    period_days=int(cfg.get("bidding", {}).get("period_days", 7)),
                                    milestone_percentage=int(cfg.get("bidding", {}).get("milestone_percentage", 50)))
            return self._json(out, status=200 if out.get("ok") else 400)

        # --- Buscar negocios con necesidad digital (HUNTER / OSM) ---
        if path == "/api/hunter/run":
            from .engine import Engine
            cfg = load_config()
            eng = Engine(config=cfg, db=self.db)
            out = eng.agents["HUNTER"].run({"area": cfg.get("lead_area", "Florianópolis")})
            return self._json({"ok": True, **out})

        # --- Negociar una consulta comercial ---
        if path == "/api/negotiate":
            from .engine import Engine
            cfg = load_config()
            eng = Engine(config=cfg, db=self.db)
            out = eng.agents["NEGOTIATOR"].run({"inquiry": data.get("inquiry", ""),
                                                "lang": data.get("lang", "es")})
            return self._json({"ok": True, **out})

        # --- Aprobar/rechazar negociación ---
        m = re.match(r"^/api/negotiation/(\d+)/(approve|reject)$", path)
        if m:
            nid, decision = int(m.group(1)), m.group(2)
            send_result = None
            if decision == "approve":
                row = self.db.query_one("SELECT * FROM negotiations WHERE id=?", (nid,))
                client = (row or {}).get("client_email")
                cfg = load_config()
                email_ok = bool(((cfg.get("email") or {}).get("enabled")))
                order = self.db.query_one("SELECT * FROM orders WHERE id=?", (row.get("order_id"),)) if row and row.get("order_id") else None
                if order and client:
                    # Aceptación comercial: crear solicitud de anticipo (PayPal principal) y enviarla por email
                    try:
                        req = orders_mod.create_deposit_request(cfg, self.db, order)
                    except Exception as e:
                        req = {"provider": None, "instructions": f"error generando anticipo: {e}"}
                    self.db.activity("ORDERS",
                                     f"Anticipo {order.get('public_id')} ({req.get('provider')}) — {req.get('instructions', '')[:180]}")
                    if email_ok:
                        from . import emailer
                        link = req.get("url") or req.get("qr") or ""
                        body = (f"Hola,\n\nGracias por aceptar. Para arrancar te envío el link de anticipo "
                                f"(50%) del pedido {order.get('public_id')} — USD {orders_mod.deposit_amount(order):.2f}.\n\n"
                                f"Pagá acá: {link or req.get('instructions','')}\n\n"
                                f"En cuanto WORKER confirme el pago, arrancamos con la producción.\n\n"
                                f"Saludos,\nSebastián — WORKERIA")
                        send_result = emailer.send_email(
                            cfg, self.db, client, f"Pedido {order.get('public_id')} — link de anticipo",
                            body, lang=row.get("lang") or "es",
                            campaign=f"deposit:{order.get('public_id')}", allow_real_send=True)
                        self.db.activity("ORDERS",
                                         f"Link de anticipo enviado a {client}: {send_result.get('status')}",
                                         "success" if send_result.get("status") == "sent" else "warn")
                    else:
                        send_result = {"ok": False, "detail": "email no configurado — anticipo creado pero NO enviado",
                                       "deposit": req}
                elif client and email_ok:
                    from . import emailer
                    body = row.get("draft") or "(sin borrador)"
                    send_result = emailer.send_email(
                        cfg, self.db, client, f"Re: tu consulta", body,
                        lang=row.get("lang") or "es", campaign=f"negotiation:{nid}",
                        allow_real_send=True)
                    self.db.activity("NEGOTIATOR",
                                     f"Negociación #{nid} aprobada y ENVIADA a {client}: {send_result.get('status')}",
                                     "success" if send_result.get("status") == "sent" else "warn")
                elif client:
                    send_result = {"ok": False, "detail": "email no configurado — borrador aprobado pero NO enviado (conectá scripts/conectar-gmail.command)"}
                    self.db.activity("NEGOTIATOR", f"Negociación #{nid} aprobada sin envío (email no configurado)", "warn")
            self.db.execute("UPDATE negotiations SET status=? WHERE id=?",
                            ("approved" if decision == "approve" else "rejected", nid))
            self.db.activity("NEGOTIATOR", f"Negociación #{nid} {decision}")
            out = {"ok": True}
            if send_result is not None:
                out["send"] = send_result
            return self._json(out)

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
        send_result = None
        if action == "approve":
            opp = self.db.query_one("SELECT * FROM opportunities WHERE id=?",
                                    (prop.get("opportunity_id"),))
            cfg = load_config()
            if opp and opp.get("source") == "freelancer":
                # Aprobación humana de propuesta Freelancer = autorización para postular.
                from . import bidding
                budget = float(opp.get("budget_usd") or 0) or None
                amount = budget if budget else float((cfg.get("bidding") or {}).get("min_budget_usd", 50))
                self.db.execute("UPDATE proposals SET status='approved' WHERE id=?", (proposal_id,))
                send_result = bidding.place_bid(cfg, self.db, opp["id"], prop["text"], amount,
                                                period_days=int((cfg.get("bidding") or {}).get("period_days", 7)),
                                                milestone_percentage=int((cfg.get("bidding") or {}).get("milestone_percentage", 50)),
                                                proposal_id=proposal_id)
                self.db.activity("SALES", f"Propuesta #{proposal_id} aprobada → Freelancer: {send_result.get('status') or send_result.get('reason', '?')}")
                return self._json({"ok": True,
                                   "status": "sent" if send_result.get("status") == "sent" else "approved",
                                   "send": send_result})
            if data.get("email"):
                from . import proposals as _proposals
                self.db.execute("UPDATE proposals SET status='approved' WHERE id=?", (proposal_id,))
                send_result = _proposals.send_approved(cfg, self.db, proposal_id,
                                                       str(data.get("email")).strip()[:160])
                self.db.activity("SALES", f"Propuesta #{proposal_id} → approved + envío solicitado")
                return self._json({"ok": True, "status": "sent" if send_result.get("status") == "sent" else "approved",
                                   "send": send_result})
            self.db.execute("UPDATE proposals SET status='approved' WHERE id=?", (proposal_id,))
            note = ("Aprobada pero NO enviada: la oportunidad es de Freelancer y falta "
                    "bidding.live=true o token — revisá bloqueos en el panel."
                    if opp and opp.get("source") == "freelancer" else
                    "Aprobada pero NO enviada: indicá el email del cliente para enviar el correo comercial.")
            self.db.activity("SALES", f"Propuesta #{proposal_id} aprobada SIN envío — {note}", "warn")
            return self._json({"ok": True, "status": "approved", "send": {"ok": False, "detail": note}})
        self.db.execute("UPDATE proposals SET status=? WHERE id=?", (mapping[action], proposal_id))

        if action == "accept":
            opp = self.db.query_one("SELECT * FROM opportunities WHERE id=?",
                                    (prop.get("opportunity_id"),))
            if opp:
                from . import policy
                cfg = load_config()
                amount = float(opp.get("budget_usd") or 0)
                decision = policy.authorize_contract(amount, cfg) if amount else {"ok": True}
                if not decision.get("ok"):
                    self.db.execute(
                        "INSERT INTO authorizations(kind, summary, requested_by, payload) VALUES (?,?,?,?)",
                        ("contract_over_limit",
                         f"Contrato por USD {amount:.2f} excede política: {decision.get('reason')}",
                         "SALES", json.dumps({"opportunity_id": opp["id"], "amount_usd": amount,
                                              "title": opp.get("title")})))
                    self.db.activity("GUARDIAN",
                                     f"Contrato BLOQUEADO por política (USD {amount:.2f}): {decision.get('reason')}. Pendiente tu autorización.",
                                     "warn")
                    return self._json({"ok": True, "status": "pending_authorization",
                                       "reason": decision.get("reason")})
                client_name = opp.get("client_name") or f"Cliente {opp['source']}#{opp['id']}"
                self.db.execute(
                    "INSERT OR IGNORE INTO clients(name, platform, contact) VALUES (?,?,?)",
                    (client_name, opp["source"], opp.get("url")))
                client = self.db.query_one(
                    "SELECT id FROM clients WHERE name=? AND platform=?", (client_name, opp["source"]))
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
            sandbox = pay.stripe_is_sandbox(cfg)
            if amount > 0:
                pay.record_income(self.db, "stripe", event_id, amount,
                                  platform="stripe",
                                  description=f"Stripe checkout {obj.get('id', '')}",
                                  verified=True, sandbox=sandbox)
                # Si la sesión pertenece a un pedido del portal → activar circuito
                ref = obj.get("client_reference_id") or ((obj.get("metadata") or {}).get("order_public_id"))
                kind = (obj.get("metadata") or {}).get("kind") or "deposit"
                if ref:
                    out = orders_mod.handle_payment_confirmed(self.db, ref, event_id, kind)
                    self.db.activity("ORDERS", f"Pago Stripe confirmado para pedido {ref}: {out}")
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
                sandbox = pay.mercadopago_is_sandbox(cfg)
                pay.record_income(self.db, "mercadopago", event_id, usd,
                                  fee_usd=fee_usd,
                                  platform="mercadopago_pix",
                                  description="Mercado Pago Pix aprobado", verified=True, sandbox=sandbox)
                ext_ref = mp.get("external_reference") or ""
                if ext_ref:
                    kind = "balance" if str(ext_ref).endswith(":balance") else "deposit"
                    public_id = str(ext_ref).split(":", 1)[0]
                    out = orders_mod.handle_payment_confirmed(self.db, public_id, event_id, kind)
                    self.db.activity("ORDERS", f"Pix confirmado para pedido {public_id}: {out}")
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
        leads = self.db.query("SELECT * FROM leads ORDER BY found_at DESC LIMIT 15")
        orders = self.db.query("SELECT * FROM orders ORDER BY id DESC LIMIT 15")
        negotiations = self.db.query(
            "SELECT * FROM negotiations ORDER BY id DESC LIMIT 10")
        deliveries = self.db.query(
            "SELECT * FROM deliveries ORDER BY id DESC LIMIT 10")
        outreach = self.db.query_one(
            "SELECT COUNT(*) sent FROM outreach_log WHERE status='sent'")
        suppressions = self.db.query_one("SELECT COUNT(*) c FROM suppressions")
        reconciliation = orders_mod.reconciliation(self.db)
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
        from .funnel import counts as funnel_counts, evidence as funnel_evidence, blockers as funnel_blockers
        funnel = funnel_counts(self.db)
        funnel_ev = funnel_evidence(self.db)
        funnel_block = funnel_blockers(cfg, self.db)
        return {
            "version": __version__,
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
            "leads": leads,
            "orders": orders,
            "negotiations": negotiations,
            "deliveries": deliveries,
            "outreach_sent": outreach["sent"] if outreach else 0,
            "suppressions": suppressions["c"] if suppressions else 0,
            "reconciliation": reconciliation,
            "operation_mode": modes.describe(cfg),
            "funnel": funnel,
            "funnel_evidence": funnel_ev,
            "funnel_blockers": funnel_block,
            "followups_pending": (self.db.query_one(
                "SELECT COUNT(*) c FROM followups WHERE status='pending'") or {"c": 0})["c"],
            "payments": {name: {"enabled": bool(p.get("enabled")),
                                "sandbox": bool(p.get("sandbox", True)) if name in ("stripe", "mercadopago", "paypal") else None,
                                "production_approved": bool(p.get("production_approved")) if name == "paypal" else None}
                         for name, p in ((cfg.get("payments") or {}).items())
                         if isinstance(p, dict)},
            "cloud_orders": {"enabled": bool((cfg.get("cloud_orders") or {}).get("enabled")),
                             "configured": bool((cfg.get("cloud_orders") or {}).get("supabase_url"))
                             and bool((cfg.get("cloud_orders") or {}).get("secret_key"))},
            "bids": self.db.query(
                "SELECT id, opportunity_id, external_id, status, created_at FROM proposals "
                "WHERE external_id IS NOT NULL ORDER BY id DESC LIMIT 10"),
            "services_catalog": public_list(),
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
