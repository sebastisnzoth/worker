"""Conector Arbeitnow — API pública oficial (https://arbeitnow.com/api/job-board-api).
Sin clave. Trabajos tech/remotos; se filtran por términos relevantes al perfil.
"""
from .base import http_get_json, make_opportunity, parse_budget_usd, strip_html

SOURCE = "arbeitnow"


def fetch(config=None, query_terms=None, limit=40):
    status, data = http_get_json("https://arbeitnow.com/api/job-board-api", timeout=25)
    if status != 200 or not isinstance(data, dict):
        return [], f"arbeitnow: HTTP {status} — {str(data)[:200]}"
    terms = [t.lower() for t in (query_terms or [
        "writer", "content", "copywriter", "translator", "assistant", "editor",
        "seo", "social media", "support", "data entry", "localization"])]
    out = []
    for job in data.get("data", []):
        title = job.get("title") or ""
        desc = strip_html(job.get("description") or "")
        tags = " ".join(job.get("tags") or [])
        haystack = f"{title} {desc} {tags}".lower()
        if not any(t in haystack for t in terms):
            continue
        remote = bool(job.get("remote"))
        out.append(make_opportunity(
            SOURCE, job.get("url") or "https://arbeitnow.com/",
            title,
            category=None,
            budget_usd=parse_budget_usd(desc, title),
            client_name=job.get("company_name"),
            requirements=desc + (" | Remoto" if remote else ""),
            published_at=str(job.get("created_at") or ""),
            is_freelance=0,
        ))
        if len(out) >= limit:
            break
    return out, None
