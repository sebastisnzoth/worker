"""SCOUT — búsqueda permanente de oportunidades en fuentes públicas reales."""
import json
from .base import Agent
from .. import search


class ScoutAgent(Agent):
    name = "SCOUT"
    role = "Búsqueda de oportunidades"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        opps, errors, consulted = search.run_search(self.config)
        for e in errors:
            self.log(f"Fuente con error — {e['source']}: {e['error']}", "warn")
        inserted = duplicates = 0
        for o in opps:
            otype = "freelance_project" if o.get("is_freelance") else "employment"
            try:
                self.db.execute(
                    """INSERT OR IGNORE INTO opportunities
                       (source, source_id, title, url, category, budget_usd, budget_raw,
                        currency, client_name, requirements, published_at, is_freelance, evidence, type)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (o["source"], o["source_id"], o["title"], o["url"], o.get("category"),
                     o.get("budget_usd"), o.get("budget_raw"), o.get("currency"),
                     o.get("client_name"), o.get("requirements"), o.get("published_at"),
                     o.get("is_freelance", 0), o.get("evidence"), otype))
                inserted += 1
            except Exception:
                duplicates += 1
        # Detección de duplicados por título normalizado (entre fuentes)
        rows = self.db.query(
            "SELECT id, SUBSTR(LOWER(title),1,80) t FROM opportunities WHERE status='new'")
        by_title = {}
        for r in rows:
            by_title.setdefault(r["t"], []).append(r["id"])
        dupes = 0
        for ids in by_title.values():
            if len(ids) > 1:
                for dup_id in ids[1:]:
                    self.db.execute("UPDATE opportunities SET status='duplicate' WHERE id=?", (dup_id,))
                    dupes += 1
        self.memory.remember("scout", "last_run", {
            "found": len(opps), "inserted": inserted, "cross_source_duplicates": dupes,
            "sources": consulted, "errors": len(errors)})
        self.log(f"Búsqueda: {len(opps)} halladas, {inserted} nuevas, "
                 f"{dupes} duplicadas entre fuentes, {len(errors)} fuentes con error")
        return {"found": len(opps), "inserted": inserted, "duplicates": dupes,
                "errors": errors, "sources": consulted}
