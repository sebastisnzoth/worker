"""SALES — propuestas comerciales en ES/PT/EN y negociación autorizada.

Regla dura: las propuestas quedan en 'pending_approval'. Nada se envía
sin aprobación humana desde el panel o la consola.
"""
from .base import Agent
from .. import proposals


class SalesAgent(Agent):
    name = "SALES"
    role = "Propuestas y negociación"

    def run(self, task=None):
        self.guard.check_emergency()
        min_budget = float(self.config.get("min_budget_usd", 50))
        rows = self.db.query(
            "SELECT * FROM opportunities WHERE status='scored' AND "
            "(budget_usd IS NULL OR budget_usd >= ?) ORDER BY score DESC LIMIT 10",
            (min_budget,))
        langs = self.config.get("languages", ["es", "pt", "en"])
        skills = self.config.get("skills", [])
        max_draft = int(self.config.get("max_tasks_per_cycle", 12))
        drafted = 0
        auto_send = bool(self.config.get("auto_send_proposals", False))
        for opp in rows:
            # Una propuesta por idioma del aviso (default: la primera del perfil)
            opp_lang = self._detect_lang(opp)
            lang = opp_lang if opp_lang in langs else langs[0]
            result = proposals.generate(opp, lang, skills, llm=self.llm)
            if self.llm is not None and not self.llm.available():
                self.log("IA no disponible — propuesta generada con plantilla local (marcada para revisión)", "warn")
            status = "approved" if auto_send else "pending_approval"
            self.db.execute(
                "INSERT INTO proposals(opportunity_id, lang, text, status) VALUES (?,?,?,?)",
                (opp["id"], lang, result["text"], status))
            self.db.execute(
                "UPDATE opportunities SET status='proposed' WHERE id=?", (opp["id"],))
            drafted += 1
            if drafted >= max_draft:
                break
        self.memory.remember("sales", "last_draft_run", {"drafted": drafted,
                                                         "mode": "auto" if auto_send else "aprobación humana"})
        self.log(f"Propuestas redactadas: {drafted} (modo: {'automático' if auto_send else 'requieren tu aprobación'})")
        return {"drafted": drafted, "pending_approval": drafted if not auto_send else 0}

    @staticmethod
    def _detect_lang(opp):
        text = f"{opp.get('title','')} {opp.get('requirements','')}".lower()
        pt_marks = ("ção", " não", " você", " para ", " com ", "preço")
        en_marks = (" the ", " and ", " with ", " for ", " you ")
        pt = sum(text.count(m) for m in pt_marks)
        en = sum(text.count(m) for m in en_marks)
        if pt > en and pt > 0:
            return "pt"
        if en > pt and en > 0:
            return "en"
        return "es"
