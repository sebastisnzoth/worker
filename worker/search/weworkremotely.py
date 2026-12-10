"""We Work Remotely — RSS público oficial (https://weworkremotely.com/remote-jobs.rss).
Fuente pública con enlace de atribución (el RSS incluye links a cada aviso).
"""
import xml.etree.ElementTree as ET
from .base import http_get_text, make_opportunity, parse_budget_usd, strip_html

SOURCE = "weworkremotely"
RSS_URL = "https://weworkremotely.com/remote-jobs.rss"


def fetch(config=None, query_terms=None, limit=40):
    status, body = http_get_text(RSS_URL, timeout=25)
    if status != 200:
        return [], f"weworkremotely: HTTP {status} — {body[:200]}"
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        return [], f"weworkremotely: RSS inválido ({e})"
    terms = [t.lower() for t in (query_terms or [
        "writer", "content", "copywriter", "translator", "assistant", "editor",
        "seo", "social media", "support", "localization", "wordpress"])]
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = strip_html(item.findtext("description") or "")
        haystack = f"{title} {desc}".lower()
        if not any(t in haystack for t in terms):
            continue
        out.append(make_opportunity(
            SOURCE, link or RSS_URL, title,
            category=None,
            budget_usd=parse_budget_usd(desc, title),
            client_name=(title.split(":", 1)[0].strip() if ":" in title else None),
            requirements=desc,
            published_at=(item.findtext("pubDate") or "").strip(),
            is_freelance=0,
        ))
        if len(out) >= limit:
            break
    return out, None
