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
