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


def ai_verify_executability(opp, llm, max_words=80):
    """Verificación por IA de que WORKER puede ejecutar el proyecto end-to-end.

    Devuelve (ok: bool, reason: str). Ante cualquier fallo del modelo devuelve
    (True, "ia_no_disponible") — la regla (classify) ya decidió y la IA solo
    veta, nunca aprueba lo que la regla rechazó ni toca el pipeline si la IA cae.
    """
    if llm is None:
        return True, "ia_no_disponible"
    try:
        if not llm.available():
            return True, "ia_no_disponible"
    except Exception:
        return True, "ia_no_disponible"
    prompt = (
        "Analizá este proyecto freelance y respondé SOLO con 'SI' o 'NO' seguido de ' - ' y un motivo "
        "de máximo 25 palabras. 'SI' significa que un agente de software puede ejecutarlo completo "
        "(desarrollo/automation/contenidos/datos/documentos/investigación) sin presencia humana "
        "permanente, sin títulos habilitantes y sin riesgos legales evidentes.\n\n"
        f"Título: {opp.get('title','')}\n"
        f"Descripción: {(opp.get('requirements') or '')[:600]}\n"
        f"Presupuesto: {opp.get('budget_raw') or opp.get('budget_usd') or 'no publicado'}")
    try:
        r = llm.chat([{"role": "user", "content": prompt}], max_tokens=40, temperature=0.0)
        text = (r.get("content") or "").strip()
        head = text.upper().split(" - ")[0].split("\n")[0].strip().rstrip(".")
        if head.startswith("NO"):
            return False, f"ia: {text[:120]}"
        return True, f"ia: {text[:80]}"
    except Exception:
        return True, "ia_error"


def ai_filter_new(db, config, llm, limit=10):
    """Segunda pasada opcional: la IA veta proyectos no ejecutables.

    Se ejecuta solo si config.selection.ai_verify está habilitado y el LLM
    responde. En duda/error, conserva la decisión rule-based (fail-open
    controlado: nunca bloquea el pipeline por fallo del modelo).
    """
    sel_cfg = (config or {}).get("selection") or {}
    if not sel_cfg.get("ai_verify", True):
        return {"checked": 0, "vetoed": 0, "note": "ai_verify desactivado"}
    rows = db.query(
        "SELECT * FROM opportunities WHERE status='new' "
        "AND (type IS NULL OR type='freelance_project') "
        "ORDER BY found_at DESC LIMIT ?", (int(limit),))
    checked = vetoed = 0
    for opp in rows:
        ok, reason = ai_verify_executability(opp, llm)
        checked += 1
        if not ok:
            db.execute(
                "UPDATE opportunities SET status='filtered', filtered_reason=? WHERE id=?",
                (reason[:250], opp["id"]))
            vetoed += 1
    return {"checked": checked, "vetoed": vetoed}
