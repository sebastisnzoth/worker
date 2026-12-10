"""ANALYST — evaluación de rentabilidad y viabilidad.

Score 0–100 basado en señales verificables de la oportunidad:
presupuesto, ajuste con skills, tipo (fijo vs empleo), frescura, fuente.
No inventa presupuestos: si falta dato, el score lo refleja con cautela.
"""
from datetime import datetime
from .base import Agent
from ..rates import get_rates
from ..selection import filter_opportunities


class AnalystAgent(Agent):
    name = "ANALYST"
    role = "Evaluación de rentabilidad"

    def _score(self, opp, skills, rates):
        score = 0.0
        budget = opp.get("budget_usd")
        if budget:
            score += min(35, budget / 12.0)          # tope en ~USD 420
        else:
            score += 8                                # desconocido ≠ gratis: puntaje cauteloso
        text = f"{opp.get('title','')} {opp.get('requirements','')}".lower()
        overlap = sum(1 for s in skills if s.lower().split("/")[0].split()[0] in text)
        score += min(30, overlap * 10)
        if opp.get("is_freelance"):
            score += 15
        # Frescura (si la fecha es parseable)
        pub = (opp.get("published_at") or "")[:10]
        try:
            days = (datetime.now() - datetime.strptime(pub, "%Y-%m-%d")).days
            if days <= 3:
                score += 10
            elif days <= 14:
                score += 6
            elif days <= 45:
                score += 2
        except ValueError:
            pass
        # Fuente con presupuesto visible vale más
        if opp.get("source") in ("freelancer",):
            score += 5
        min_budget = float(self.config.get("min_budget_usd", 50))
        if budget is not None and budget < min_budget:
            score -= 25                               # penaliza inviables
        return round(max(0.0, min(100.0, score)), 1)

    def run(self, task=None):
        self.guard.check_emergency()
        skills = self.config.get("skills", [])
        rates = get_rates()
        # Selección inteligente: descartar empleo convencional y no-digitales
        sel = filter_opportunities(self.db, self.config)
        if sel["filtered"]:
            self.log(f"Descartadas {sel['filtered']} (empleo/no digital/budget) — {sel['accepted']} aptas", "info")
        # Segunda pasada con IA (veto de no ejecutables; fail-open controlado)
        try:
            from ..selection import ai_filter_new
            ai_res = ai_filter_new(self.db, self.config, self.llm)
            if ai_res.get("vetoed"):
                self.log(f"IA vetó {ai_res['vetoed']} proyectos no ejecutables (de {ai_res['checked']} revisados)", "info")
        except Exception as e:
            self.log(f"IA de selección no disponible ({e}); decisión rule-based vigente", "warn")
        rows = self.db.query("SELECT * FROM opportunities WHERE status='new' LIMIT 100")
        scored = 0
        for opp in rows:
            score = self._score(opp, skills, rates)
            self.db.execute(
                "UPDATE opportunities SET score=?, status='scored', verified_at=datetime('now') WHERE id=?",
                (score, opp["id"]))
            scored += 1
        self.log(f"Evaluadas {scored} oportunidades (1 USD = BRL {rates['BRL']:.2f} / "
                 f"ARS {rates['ARS']:.2f} — {rates.get('source','')})")
        return {"scored": scored, "rates_date": rates.get("date")}
