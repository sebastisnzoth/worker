"""Clase base de los agentes de WORKER."""


class Agent:
    name = "AGENT"
    role = ""

    def __init__(self, db, memory, llm, guard, config):
        self.db = db
        self.memory = memory
        self.llm = llm
        self.guard = guard
        self.config = config

    # --- utilidades compartidas ---
    def log(self, message, level="info"):
        self.db.activity(self.name, message, level)

    def briefing(self):
        return {
            "goal_usd": self.config.get("monthly_goal_usd", 2000),
            "budget_max_usd": self.config.get("budget_max_usd", 0),
            "emergency_stop": self.guard.emergency_active(),
        }

    def run(self, task=None):
        raise NotImplementedError
