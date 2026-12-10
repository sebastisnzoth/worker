"""Conector Freelancer.com — API oficial (requiere token OAuth2).

Endpoint documentado: GET https://www.freelancer.com/api/projects/0.1/projects/active
Requiere encabezado 'Authorization: Bearer <token>' (developers.freelancer.com).
Sin token configurado devuelve un aviso honesto y cero datos fabricados.
"""
import os
from .base import http_get_json, make_opportunity, parse_budget_usd, strip_html

SOURCE = "freelancer"
API = "https://www.freelancer.com/api/projects/0.1/projects/active"


def fetch(config=None, query_terms=None, limit=20):
    plat = ((config or {}).get("platforms") or {}).get("freelancer") or {}
    token = os.environ.get("WORKER_FREELANCER_TOKEN") or plat.get("api_key") or ""
    if not plat.get("enabled") or not token:
        return [], ("freelancer: no autorizado. Configurá platforms.freelancer.enabled=true y "
                    "WORKER_FREELANCER_TOKEN en config.local.json (developers.freelancer.com). "
                    "WORKER no simula proyectos de Freelancer.")
    headers = {"Authorization": f"Bearer {token}"}
    import urllib.parse
    params = {"limit": str(min(limit, 50)), "compact": "true"}
    url = API + "?" + urllib.parse.urlencode(params)
    status, data = http_get_json(url, timeout=25, headers=headers)
    if status != 200 or not isinstance(data, dict):
        return [], f"freelancer: HTTP {status} — {str(data)[:200]}"
    out = []
    for proj in (data.get("result", {}) or {}).get("projects", []) or []:
        title = proj.get("title") or ""
        budget = proj.get("budget") or {}
        budget_usd = None
        try:
            minimum = float(budget.get("minimum") or 0)
            maximum = float(budget.get("maximum") or 0)
            budget_usd = round((minimum + maximum) / 2, 2) if (minimum and maximum) else None
        except (TypeError, ValueError):
            pass
        out.append(make_opportunity(
            SOURCE,
            f"https://www.freelancer.com/projects/{proj.get('id')}",
            title,
            category=None,
            budget_usd=budget_usd,
            budget_raw=str(budget) if budget else None,
            requirements=strip_html(proj.get("description") or ""),
            published_at=str(proj.get("time_submitted") or ""),
            is_freelance=1,
        ))
        if len(out) >= limit:
            break
    return out, None
