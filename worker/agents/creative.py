"""CREATIVE — producción de contenido multimedia (copies, guiones, prompts).

WORKER no renderiza video/imagen de forma autónoma en este entorno:
produce guiones, copies, estructuras y prompts listos para las herramientas
de diseño del usuario, y lo dice explícitamente.
"""
from .base import Agent
from .. import deliverables


class CreativeAgent(Agent):
    name = "CREATIVE"
    role = "Producción multimedia"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        brand = task.get("brand") or "cliente"
        kind = task.get("kind", "social_calendar")
        if kind == "social_calendar":
            path = deliverables.social_calendar(brand, days=int(task.get("days", 30)),
                                                lang=task.get("lang", "es"))
        elif kind == "video_script":
            script = (
                f"# Guion de video corto — {brand}\n\n"
                f"**Gancho (0–3s):** [frase que corta el scroll]\n"
                f"**Problema (3–10s):** situación que vive tu cliente\n"
                f"**Solución (10–40s):** cómo {brand} lo resuelve, 3 pasos\n"
                f"**Prueba (40–50s):** caso/testimonio\n"
                f"**CTA (50–60s):** escribinos 'INFO' por DM\n\n"
                f"_Estructura generada por WORKER. La grabación/edición la hace el cliente o su equipo._\n"
            )
            import os
            from datetime import datetime
            path = os.path.join(deliverables.DELIVERABLES_DIR,
                                f"guion_{deliverables._slug(brand)}.md")
            os.makedirs(deliverables.DELIVERABLES_DIR, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(script)
        else:
            path = deliverables.social_calendar(brand, days=30, lang=task.get("lang", "es"))
        self.log(f"Contenido generado para '{brand}': {os.path.basename(path)}", "success")
        return {"path": path}
