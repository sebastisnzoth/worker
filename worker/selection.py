"""Selección inteligente de trabajos — solo digitales ejecutables por WORKER.

Descarta:
- empleos convencionales / presencia humana permanente (is_freelance=0, tipo empleo)
- no digitales (categorías fuera de DIGITAL_HINTS)
- fuera de presupuesto (< min_budget_usd cuando hay presupuesto publicado)

Anota el motivo en `filtered_reason` y deja el estado en 'filtered' para que
ANALYST no los puntúe ni SALES proponga. Ningún dato se inventa: lo que no
matchea queda excluido, nunca "corregido".
"""
import re

DIGITAL_HINTS = [
    "desarrollo", "program", "web", "frontend", "backend", "fullstack", "full stack",
    "automatiz", "script", "python", "javascript", "typescript", "react", "vue",
    "wordpress", "sitio", "pagina web", "landing", "app", "api", "integracion",
    "integración", "bug", "corrección de código", "codigo", "código",
    "traduc", "redacc", "contenido", "copywrit", "seo", "blog", "articulo", "artículo",
    "datos", "data", "excel", "spreadsheet", "planilha", "hoja de cálculo", "csv",
    "planilla", "investigacion", "investigación", "research", "lead",
    "documento", "informe", "report", "chatbot", "automatización", "spreadsheet",
    "email marketing", "newsletter", "crm", "no-code", "zapier", "make.com", "n8n",
    "ecommerce", "descripcion", "descripción", "social media", "calendario de contenidos",
]

NON_DIGITAL_HINTS = [
    "presencial", "onsite", "on-site", "full-time", "full time", "tiempo completo",
    "contrato indefinido", "efectivo", "salario fijo", "employee", "staff",
    "relocation", "relocaliz", "visa", "oficina", "presencialmente",
]


def classify(opp, min_budget_usd=50.0):
    """Devuelve (verdict, reason, kind).
    verdict: 'accept' | 'filter'
    kind: freelance_project|employment|direct_lead
    """
    text = f"{opp.get('title','')} {opp.get('requirements','') or ''} {opp.get('category','') or ''}".lower()
    is_free = bool(opp.get("is_freelance"))
    if not is_free:
        return "filter", "empleos convencionales o presencia humana permanente (is_freelance=0)", "employment"
    for hint in NON_DIGITAL_HINTS:
        if hint in text:
            return "filter", f"requiere presencia/contrato ({hint})", "employment"
    if not any(hint in text for hint in DIGITAL_HINTS):
        return "filter", "sin señales de trabajo digital ejecutable por WORKER", "freelance_project"
    budget = opp.get("budget_usd")
    if budget is not None and budget < min_budget_usd:
        return "filter", f"presupuesto USD {budget:.0f} < mínimo USD {min_budget_usd:.0f}", "freelance_project"
    return "accept", None, "freelance_project"


def filter_opportunities(db, config, limit=500):
    """Marca oportunidades 'new' filtradas con motivo. Devuelve resumen."""
    min_budget = float((config or {}).get("min_budget_usd", 50))
    rows = db.query("SELECT * FROM opportunities WHERE status='new' LIMIT ?", (limit,))
    accepted = filtered = 0
    reasons = {}
    for opp in rows:
        verdict, reason, kind = classify(opp, min_budget)
        if verdict == "accept":
            db.execute("UPDATE opportunities SET type=? WHERE id=?", (kind, opp["id"]))
            accepted += 1
        else:
            db.execute(
                "UPDATE opportunities SET status='filtered', filtered_reason=?, type=? WHERE id=?",
                (reason, kind, opp["id"]))
            filtered += 1
            reasons[reason] = reasons.get(reason, 0) + 1
    return {"accepted": accepted, "filtered": filtered, "reasons": reasons}
