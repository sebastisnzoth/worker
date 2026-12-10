"""Conector Upwork — API OFICIAL (GraphQL).

Upwork requiere una cuenta de desarrollador (https://www.upwork.com/developers/)
y un token OAuth2 con permisos de lectura de mercado. Sin permisos, Upwork
no publica una búsqueda abierta de trabajos.

WORKER implementa la llamada real a la API oficial pero JAMÁS simula datos:
- Sin token/permisos → informa exactamente qué falta (no devuelve trabajos inventados).
- Con token: POST a https://www.upwork.com/api/graphql/v1 (GraphQL) con la
  query oficial marketplaceJobPostingsSearch. El esquema exacto puede variar
  según la versión de la API aprobada para tu cuenta; cualquier error HTTP/GraphQL
  se reporta tal como llega.
"""
import os
import json
from .base import make_opportunity, strip_html
from ..rates import get_rates

SOURCE = "upwork"
GRAPHQL_URL = "https://www.upwork.com/api/graphql/v1"

QUERY = """
query MarketplaceJobSearch($query: String!, $first: Int!) {
  marketplaceJobPostings(first: $first, query: $query) {
    edges {
      node {
        id
        title
        overview
        createdDateTime
        budget { amount currencyCode }
        fixedPriceTerms { amount { amount currencyCode } }
        client { displayName country }
        permalink
      }
    }
  }
}
"""


def _cfg(config):
    return ((config or {}).get("platforms") or {}).get("upwork") or {}


def validate_token(config):
    plat = _cfg(config)
    token = os.environ.get("WORKER_UPWORK_TOKEN") or plat.get("api_key") or ""
    if not plat.get("enabled") or not token:
        return {"ok": False,
                "detail": "Upwork sin permisos configurados",
                "howto": ("1) Solicitá acceso a la API en upwork.com/developers/ "
                          "2) Conseguí OAuth2 access token con scopes de mercado "
                          "3) platforms.upwork.enabled=true + WORKER_UPWORK_TOKEN en config.local.json")}
    import urllib.request
    body = json.dumps({"query": "query { __schema { queryType { name } } }"}).encode()
    req = urllib.request.Request(GRAPHQL_URL, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if "errors" in data:
            return {"ok": False, "detail": "GraphQL rechazó el token o los scopes",
                    "raw": str(data["errors"])[:300]}
        return {"ok": True, "detail": "token aceptado por la API oficial de Upwork"}
    except Exception as e:
        return {"ok": False, "detail": f"conexión fallida o token inválido: {e}"}


def fetch(config=None, query_terms=None, limit=20):
    plat = _cfg(config)
    token = os.environ.get("WORKER_UPWORK_TOKEN") or plat.get("api_key") or ""
    if not plat.get("enabled") or not token:
        return [], ("upwork: sin permisos. Requiere cuenta de desarrollador y OAuth2 con scopes "
                    "de mercado (upwork.com/developers). WORKER no inventa trabajos de Upwork.")
    import urllib.request
    import urllib.error
    query = " ".join(query_terms or ["writer", "copywriting", "translation", "data entry"])
    body = json.dumps({"query": QUERY, "variables": {"query": query, "first": int(min(limit, 50))}}).encode()
    req = urllib.request.Request(GRAPHQL_URL, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return [], f"upwork: HTTP {e.code} — {e.read().decode('utf-8', errors='replace')[:300]}"
    except Exception as e:
        return [], f"upwork: error de red — {e}"
    if "errors" in data:
        return [], f"upwork GraphQL errors — {str(data['errors'])[:300]}"
    out = []
    edges = (((data.get("data") or {}).get("marketplaceJobPostings") or {}).get("edges") or [])
    for edge in edges:
        node = edge.get("node") or {}
        budget = (node.get("budget") or {})
        amount = budget.get("amount")
        currency = budget.get("currencyCode") or "USD"
        budget_usd = None
        if amount:
            try:
                amt = float(amount)
                if currency.upper() == "USD":
                    budget_usd = amt
                else:
                    rates = get_rates()
                    bkey = currency.upper()
                    # Frankfurter no trae ARS oficial a veces; intentar BRL si aplica
                    if bkey in ("BRL", "ARS") and rates.get(bkey):
                        budget_usd = round(amt / rates[bkey], 2)
                    else:
                        budget_usd = None
            except (TypeError, ValueError):
                budget_usd = None
        out.append(make_opportunity(
            SOURCE, node.get("permalink") or f"https://www.upwork.com/jobs/~{node.get('id')}",
            node.get("title") or "",
            category=None, budget_usd=budget_usd,
            budget_raw=f"{currency} {amount}" if amount else None,
            currency=currency,
            client_name=((node.get("client") or {}).get("displayName")),
            requirements=strip_html(node.get("overview") or ""),
            published_at=node.get("createdDateTime") or "",
            is_freelance=1))
    return out, None
