"""NEGOTIATOR — responde consultas comerciales dentro de políticas autorizadas."""
from .base import Agent
from .. import negotiator


class NegotiatorAgent(Agent):
    name = "NEGOTIATOR"
    role = "Negociación y respuestas comerciales"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        inquiry = task.get("inquiry") or task.get("message") or ""
        if not inquiry.strip():
            self.log("Sin consulta para negociar", "warn")
            return {"ok": False, "detail": "inquiry vacío"}
        lang = task.get("lang", "es")
        result = negotiator.draft_response(inquiry, self.config, llm=self.llm, lang=lang)
        # Registrar en la base para aprobación
        self.db.execute(
            "INSERT INTO negotiations(order_id, opportunity_id, lang, incoming, draft, decision, status) "
            "VALUES (?,?,?,?,?,?,?)",
            (task.get("order_id"), task.get("opportunity_id"), lang,
             inquiry[:4000], result["draft"], result["decision"], result["status"]))
        level = "success" if result["decision"] == "within_policy" else "warn"
        self.log(f"Negociación ({result['decision']}): {'auto' if not result['requires_human'] else 'requiere tu aprobación'}", level)
        return result
