"""BUILDER — ejecutor de trabajos contratados (entregables funcionales).

Si la tarea trae `order_id` (pedido interno), el entregable se genera en un
workspace aislado por pedido (data/workspaces/<public_id>), queda versionado,
validado (existencia, no vacío, sin placeholders, CSV parsea / .py compila)
y registrado en manifest.json + qa_report.json. Sin order_id se comporta
como antes (data/deliverables).
"""
import os
import shutil
from .base import Agent
from .. import deliverables, workspaces


class BuilderAgent(Agent):
    name = "BUILDER"
    role = "Ejecución de trabajos"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        kind = task.get("deliverable", "article")
        lang = task.get("lang", "es")
        topic = task.get("topic") or task.get("title") or "entregable"
        order_id = task.get("order_id")
        ws = None
        order = None
        if order_id:
            order = self.db.query_one("SELECT * FROM orders WHERE id=?", (int(order_id),))
            if order:
                ws = workspaces.for_order(self.db, order)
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
            result = {"path": path}
            if ws:
                # Copiar al workspace aislado y validar ahí
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                ws_src_path, entry = workspaces.save_artifact(ws, os.path.basename(path), content)
                passed, checks = workspaces.validate_artifact(ws_src_path)
                report = workspaces.write_qa_report(ws, ws_src_path, passed, checks)
                result.update({"path": ws_src_path, "workspace": ws["root"],
                               "qa_passed": passed, "qa_report": report,
                               "sha256": entry["sha256"]})
                self.log(f"Workspace {os.path.basename(ws['root'])}: {len(checks)} validaciones "
                         f"{'OK' if passed else 'CON FALLAS'}", "success" if passed else "warn")
            self.log(f"Entregable generado: {os.path.basename(result['path'])}", "success")
            return result
        except Exception as e:
            self.log(f"Error generando entregable '{kind}': {e}", "error")
            raise
