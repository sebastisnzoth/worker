"""Conector Remote OK — API pública oficial (https://remoteok.com/api).
Sin clave. Requiere atribución con enlace a Remote OK (lo hacemos vía evidence/url).
"""
import time
from .base import http_get_json, make_opportunity, parse_budget_usd, strip_html

SOURCE = "remoteok"


def fetch(config=None, query_terms=None, limit=40):
    status, data = http_get_json("https://remoteok.com/api", timeout=25,
                                 headers={"User-Agent": "WORKER/1.0 (+https://github.com/sebastisnzoth/worker)"})
    if status != 200 or not isinstance(data, list):
        return [], f"remoteok: HTTP {status} — {str(data)[:200]}"
    terms = [t.lower() for t in (query_terms or [
        "writer", "content", "copywriter", "translator", "data entry",
        "virtual assistant", "editor", "seo", "social media", "wordpress", "excel"])]
    out = []
    for job in data:
        if not isinstance(job, dict) or not job.get("position"):
            continue  # el primer elemento es el aviso legal de la API
        tags = " ".join(job.get("tags") or [])
        haystack = f"{job.get('position','')} {tags} {strip_html(job.get('description',''))}".lower()
        if not any(t in haystack for t in terms):
            continue
        budget = parse_budget_usd(job.get("salary_min"), job.get("salary_max"), tags)
        out.append(make_opportunity(
            SOURCE, job.get("url") or job.get("apply_url") or "https://remoteok.com/",
            job.get("position") or "",
            category=None,
            budget_usd=budget,
            client_name=job.get("company"),
            requirements=strip_html(job.get("description") or ""),
            published_at=job.get("date") or time.strftime("%Y-%m-%d"),
            is_freelance=0,
        ))
        if len(out) >= limit:
            break
    return out, None
