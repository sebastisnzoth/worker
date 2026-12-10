"""Base de conectores de búsqueda de oportunidades reales.

Cada conector implementa fetch(config) -> list[Opportunity dict].
Los conectores JAMÁS inventan datos: si la fuente no responde, devuelven
un error registrado y cero oportunidades fabricadas.
"""
import hashlib
import json
import re
import html
import urllib.request
import urllib.error

USER_AGENT = "WORKER/1.0 (+https://github.com/sebastisnzoth/worker)"


def http_get_json(url, timeout=20, headers=None):
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", errors="replace")[:300]}
    except Exception as e:
        return 0, {"error": str(e)}


def http_get_text(url, timeout=20, headers=None):
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT, "Accept": "text/html", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")[:500]
    except Exception as e:
        return 0, str(e)


def strip_html(text):
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(text))
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def stable_id(url, title=""):
    return hashlib.sha256(f"{url}|{title}".encode("utf-8")).hexdigest()[:24]


def _num(s, thousands_sep=",", decimal_sep="."):
    s = s.replace(thousands_sep, "")
    if thousands_sep != ".":
        # El punto queda como separador decimal
        s = s.replace(".", ".")
    return float(s)


def parse_budget_usd(*texts):
    """Extrae presupuesto estimado en USD de texto libre. None si no hay."""
    blob = " ".join(str(t or "") for t in texts)
    # (patrón, factor a USD, miles, decimal)
    patterns = [
        (r"R\$\s*(\d{1,3}(?:\.\d{3})*(?:,\d+)?|\d+)", 0.19, ".", ","),
        (r"US\$\s*(\d{1,3}(?:\.\d{3})*(?:,\d+)?|\d+)", 1.0, ".", ","),
        (r"€\s*(\d{1,3}(?:\.\d{3})*(?:,\d+)?|\d+)", 1.08, ".", ","),
        (r"USD\s*\$?\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+)", 1.0, ",", "."),
        (r"(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+)\s*(?:USD|dólares|dolares|dollars|usd)\b", 1.0, ",", "."),
        (r"\$\s*(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+)", 1.0, ",", "."),
    ]
    for pattern, factor, miles, dec in patterns:
        m = re.search(pattern, blob, re.IGNORECASE)
        if not m:
            continue
        s = m.group(1).replace(miles, "")
        if dec == ",":
            s = s.replace(",", ".")
        try:
            return round(float(s) * factor, 2)
        except ValueError:
            continue
    return None


def make_opportunity(source, url, title, category=None, budget_usd=None,
                     budget_raw=None, currency=None, client_name=None,
                     requirements=None, published_at=None, is_freelance=1):
    return {
        "source": source,
        "source_id": stable_id(url, strip_html(title)[:300]),
        "url": url,
        "title": strip_html(title)[:300],
        "category": category,
        "budget_usd": budget_usd,
        "budget_raw": budget_raw or (f"USD {budget_usd}" if budget_usd else None),
        "currency": currency or "USD",
        "client_name": client_name,
        "requirements": strip_html(requirements or "")[:2000],
        "published_at": published_at,
        "is_freelance": int(is_freelance),
        "evidence": url,
    }
