"""MAILER — canal comercial autorizado por correo: envía (con límites) y registra respuestas."""
from .base import Agent
from .. import emailer


class MailerAgent(Agent):
    name = "MAILER"
    role = "Correo comercial autorizado"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        op = task.get("op", "check_replies")
        email_cfg = self.config.get("email", {})
        if op == "check_replies":
            result = emailer.check_replies(self.config, self.db)
            self.log(f"Respuestas procesadas: {result.get('replies', 0)}"
                     + (f" ({result['detail']})" if result.get("detail") else ""),
                     "info" if result.get("ok") else "warn")
            return result
        if op == "reply_payment_link":
            # Envía al cliente el pedido recién creado (si está configurado y aprobado)
            result = self._send_payment_link(task)
            return result
        if op == "send":
            result = emailer.send_email(
                self.config, self.db,
                to_addr=task.get("to", ""),
                subject=task.get("subject", "(sin asunto)"),
                body=task.get("body", ""),
                lang=task.get("lang", "es"),
                campaign=task.get("campaign", "manual"),
                allow_real_send=bool(task.get("allow_real_send", True)))
            self.log(f"Outreach → {task.get('to','?')}: {result.get('status') or result.get('detail')}",
                     "success" if result.get("ok") else "warn")
            return result
        self.log(f"Operación desconocida: {op}", "warn")
        return {"ok": False, "detail": f"op desconocida {op}"}

    def _send_payment_link(self, task):
        import json as _json
        from .. import modes, orders as orders_mod
        order_id = int(task.get("order_id") or 0)
        order = self.db.query_one("SELECT * FROM orders WHERE id=?", (order_id,))
        if not order:
            return {"ok": False, "detail": "pedido no existe"}
        cfg = self.config
        if not modes.allows(cfg, "send_email") and not task.get("allow_real_send"):
            return {"ok": False, "detail": "modo no autoriza envío (supervised requiere aprobación)"}
        deposit = orders_mod.deposit_amount(order)
        subject = f"Pedido {order['public_id']} — anticipo USD {deposit:.2f}"
        body = (f"¡Gracias! Tu pedido {order['public_id']} ({order['title']}) quedó registrado. "
                f"El anticipo es USD {deposit:.2f}. Te paso el detalle de pago a continuación:\n\n"
                f"(Ver detalle en tu panel o pedime el link de pago si no te llegó.)")
        result = __import__("worker.emailer", fromlist=["send_email"]).send_email(
            cfg, self.db, order["client_email"], subject, body,
            lang=order.get("lang") or "es", campaign="order_deposit",
            allow_real_send=bool(task.get("allow_real_send", True)))
        self.log(f"Link de pago pedido {order['public_id']}: {result.get('status')}",
                 "success" if result.get("ok") else "warn")
        return result
