"""BUILDER — ejecutor de trabajos contratados (entregables funcionales)."""
import os
from .base import Agent
from .. import deliverables


class BuilderAgent(Agent):
    name = "BUILDER"
    role = "Ejecución de trabajos"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        kind = task.get("deliverable", "article")
        lang = task.get("lang", "es")
        topic = task.get("topic") or task.get("title") or "entregable"
        try:
            if kind == "article":
                path = deliverables.article(topic, lang=lang, words=int(task.get("words", 800)))
            elif kind == "product_descriptions":
                path = deliverables.product_descriptions(task.get("products", [topic]), lang=lang)
            elif kind == "email_sequence":
                path = deliverables.email_sequence(topic, lang=lang)
            elif kind == "research_brief":
                path = deliverables.research_brief(topic, lang=lang)
            elif kind == "social_calendar":
                path = deliverables.social_calendar(task.get("brand", topic),
                                                    days=int(task.get("days", 30)), lang=lang)
            elif kind == "clean_csv":
                path = deliverables.clean_csv(task["csv_path"])
            else:
                path = deliverables.article(topic, lang=lang)
            self.log(f"Entregable generado: {os.path.basename(path)}", "success")
            return {"path": path}
        except Exception as e:
            self.log(f"Error generando entregable '{kind}': {e}", "error")
            raise
