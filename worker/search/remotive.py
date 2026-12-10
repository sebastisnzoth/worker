"""Conector Remotive — API pública oficial de trabajos remotos.
https://remotive.com/api/remote-jobs?search=<query>
Sin clave. Uso permitido citando la fuente con enlace (requisito de Remotive).
"""
import urllib.parse
from .base import http_get_json, make_opportunity, parse_budget_usd, strip_html

SOURCE = "remotive"


def fetch(config=None, query_terms=None, limit=40):
    query = " ".join(query_terms or ["writing", "translation", "data entry"])
    url = f"https://remotive.com/api/remote-jobs?search={urllib.parse.quote_plus(query)}&limit={limit}"
    status, data = http_get_json(url, timeout=25)
    if status != 200 or not isinstance(data, dict):
        return [], f"remotive: HTTP {status} — {str(data)[:200]}"
    out = []
    for job in data.get("jobs", []):
        title = job.get("title") or ""
        desc = strip_html(job.get("description") or "")
        budget = parse_budget_usd(job.get("salary") or "")
        out.append(make_opportunity(
            SOURCE, job.get("url") or url, title,
            category=(job.get("category") or "").lower() or None,
            budget_usd=budget,
            budget_raw=job.get("salary") or None,
            currency="USD",
            client_name=job.get("company_name"),
            requirements=desc,
            published_at=job.get("publication_date"),
            is_freelance=0,  # Remotive publica empleos remotos; no todos son freelance
        ))
    return out, None
