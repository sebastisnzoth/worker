"""HUNTER — captación directa de clientes en negocios con necesidad digital verificable."""
from .base import Agent
from ..search import osm


class HunterAgent(Agent):
    name = "HUNTER"
    role = "Captación directa"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        area = task.get("area") or self.config.get("lead_area", "Florianópolis")
        categories = task.get("categories")
        limit = int(task.get("limit", 40))
        leads, error = osm.fetch_osm_leads(area=area, categories=categories, limit=limit)
        if error:
            self.log(f"HUNTER sin datos: {error}", "warn")
            return {"leads_found": 0, "error": error, "area": area}
        inserted = osm.store_leads(self.db, leads)
        self.memory.remember("hunter", "last_run", {"area": area, "found": len(leads), "inserted": inserted})
        self.log(f"Captación directa ({area}): {len(leads)} negocios sin web, {inserted} nuevos leads")
        return {"leads_found": len(leads), "inserted": inserted, "area": area}
