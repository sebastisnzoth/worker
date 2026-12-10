"""QA — control de calidad antes de entregar."""
import os
from .base import Agent
from .. import deliverables


class QAAgent(Agent):
    name = "QA"
    role = "Control de calidad"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        path = task.get("path")
        if not path:
            # Revisar el entregable más reciente si no se especifica
            recent = self.db.query(
                "SELECT result FROM jobs WHERE agent='BUILDER' AND status='done' "
                "ORDER BY id DESC LIMIT 1")
            if recent and recent[0]["result"]:
                import json
                try:
                    path = json.loads(recent[0]["result"]).get("path")
                except Exception:
                    path = None
        if not path or not os.path.exists(path):
            self.log("QA sin archivo para revisar (pasá 'path' en la tarea)", "warn")
            return {"passed": False, "reason": "missing_file"}
        passed, results = deliverables.qa_review(path)
        for name, ok in results:
            self.log(f"QA {'OK' if ok else 'FALLA'}: {name}", "info" if ok else "warn")
        self.log(f"QA {'APROBADO' if passed else 'REQUIERE REVISIÓN'}: {os.path.basename(path)}",
                 "success" if passed else "warn")
        return {"passed": passed, "path": path}
