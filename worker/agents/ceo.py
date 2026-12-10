"""CEO — dirección estratégica: decide foco y prioridades desde el estado real."""
from .base import Agent
from .. import queue as _q


class CEOAgent(Agent):
    name = "CEO"
    role = "Dirección estratégica"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        allow_scout = bool(task.get("allow_scout", True))
        state = self.db.query_one(
            "SELECT "
            " (SELECT COUNT(*) FROM opportunities WHERE status='new') new_opps,"
            " (SELECT COUNT(*) FROM opportunities WHERE status='scored') scored_opps,"
            " (SELECT COUNT(*) FROM proposals WHERE status='pending_approval') pending_props,"
            " (SELECT COUNT(*) FROM contracts WHERE status='active') active_contracts,"
            " (SELECT COUNT(*) FROM leads WHERE status='new') new_leads,"
            " (SELECT COUNT(*) FROM orders WHERE status='pending_payment') pending_orders,"
            " (SELECT COALESCE(SUM(amount_usd),0) FROM ledger WHERE kind='income' AND verified=1 AND COALESCE(sandbox,0)=0) income_usd"
        )
        goal = float(self.config.get("monthly_goal_usd", 2000))
        progress = round((state["income_usd"] / goal) * 100, 1) if goal else 0.0
        decision = {
            "progress_pct": progress,
            "income_usd": round(state["income_usd"], 2),
            "gap_usd": round(max(0.0, goal - state["income_usd"]), 2),
            "new_opps": state["new_opps"],
            "scored_opps": state["scored_opps"],
        }
        q = _q.JobQueue(self.db)
        enqueued = []
        if state["new_opps"] == 0 and allow_scout:
            q.enqueue("SCOUT", "search_sources", {}, priority=1)
            enqueued.append("SCOUT:search_sources")
        if state["new_opps"] > 0:
            q.enqueue("ANALYST", "score_opportunities", {}, priority=2)
            enqueued.append("ANALYST:score_opportunities")
        if state["scored_opps"] > 0:
            q.enqueue("SALES", "draft_proposals", {}, priority=3)
            enqueued.append("SALES:draft_proposals")
        if state["new_leads"] == 0 and allow_scout:
            q.enqueue("HUNTER", "find_local_businesses", {}, priority=6)
            enqueued.append("HUNTER:find_local_businesses")
        q.enqueue("MAILER", "check_replies", {}, priority=8)
        enqueued.append("MAILER:check_replies")
        state["enqueued"] = enqueued
        self.memory.remember("ceo", "last_briefing", decision)
        turn_note = ""
        if self.llm is not None and self.llm.available():
            try:
                r = self.llm.chat([
                    {"role": "system", "content": "Sos el CEO de una operación freelance pequeña y disciplinada. Respondé en 2 líneas máximo."},
                    {"role": "user", "content": f"Estado: {decision}. ¿Cuál es la prioridad de hoy para llegar a USD {goal}/mes?"},
                ], max_tokens=120, temperature=0.4)
                turn_note = r["content"].strip()
                self.memory.remember("ceo", "last_directive", turn_note)
            except Exception as e:
                self.log(f"LLM no disponible para directiva ({e}); sigo con reglas locales", "warn")
        state["directive"] = turn_note or (
            "Foco: más propuestas aprobadas por día. Priorizar trabajos con presupuesto claro.")
        self.log(f"Briefing: progreso {progress}% — encolado: {', '.join(enqueued) or 'nada'}")
        return state
