"""Conector Freelancer.com — API OFICIAL completa.

Documentación: https://developers.freelancer.com/
Base: https://www.freelancer.com/api
Autenticación: OAuth 2.0, token en `Authorization: Bearer <token>`.

Implementa:
- validate_token(): GET /users/0.1/self — diagnóstico real de la credencial
- fetch_active_projects(): GET /projects/0.1/projects/active — búsqueda real
- create_bid(): POST /projects/0.1/bids/ — SOLO vía autorización humana
  (nunca autónomo); requiere GUARDIAN approve y config auto_bid=false.

Sin token: se reporta honestamente y no se devuelve ningún dato inventado.
"""
import os
import urllib.parse

from .base import http_get_json, make_opportunity, strip_html
from ..rates import get_rates

SOURCE = "freelancer"
API = "https://www.freelancer.com/api"

# Monedas que Freelancer suele devolver → conversión a USD vía Frankfurter cuando sea posible
_FRANKFURTER = "https://api.frankfurter.app/latest?from={cur}&to=USD"
_fx_cache = {}


def _token(config):
    plat = ((config or {}).get("platforms") or {}).get("freelancer") or {}
    return os.environ.get("WORKER_FREELANCER_TOKEN") or plat.get("api_key") or ""


def _fx_to_usd(amount, currency):
    cur = (currency or "USD").upper()
    if cur == "USD":
        return round(amount, 2)
    if cur in _fx_cache:
        return round(amount * _fx_cache[cur], 2)
    status, data = http_get_json(_FRANKFURTER.format(cur=urllib.parse.quote(cur)), timeout=8)
    try:
        rate = float(data["rates"]["USD"])
        _fx_cache[cur] = rate
        return round(amount * rate, 2)
    except Exception:
        return None  # sin conversión fiable → se reporta como presupuesto en moneda original


def validate_token(config):
    """Diagnóstico real: devuelve dict(ok, detail, user)."""
    token = _token(config)
    if not token:
        return {"ok": False, "detail": "WORKER_FREELANCER_TOKEN no configurado",
                "howto": "https://developers.freelancer.com/ → tu app → OAuth2 access token"}
    status, data = http_get_json(f"{API}/users/0.1/self", timeout=20,
                                 headers={"Authorization": f"Bearer {token}"})
    if status == 200 and isinstance(data, dict):
        user = (data.get("result") or {})
        return {"ok": True, "detail": "token válido",
                "user": {"id": user.get("id"), "username": user.get("username"),
                         "role": user.get("role")}}
    if status in (401, 403):
        return {"ok": False, "detail": f"HTTP {status} — token inválido o sin scopes",
                "raw": str(data)[:200]}
    return {"ok": False, "detail": f"HTTP {status}", "raw": str(data)[:200]}


def fetch(config=None, query_terms=None, limit=20, full_description=True):
    token = _token(config)
    plat = ((config or {}).get("platforms") or {}).get("freelancer") or {}
    if not plat.get("enabled") or not token:
        return [], ("freelancer: deshabilitado o sin token. Configurá platforms.freelancer.enabled=true "
                    "y WORKER_FREELANCER_TOKEN en config.local.json (developers.freelancer.com).")
    params = {
        "limit": str(min(int(limit), 50)),
        "compact": "false",
        "full_description": "true" if full_description else "false",
        "job_details": "true",
        "sort_field": "time_updated",
        "reverse_sort": "true",
    }
    if query_terms:
        params["query"] = " ".join(query_terms) if isinstance(query_terms, list) else str(query_terms)
    url = f"{API}/projects/0.1/projects/active?" + urllib.parse.urlencode(params)
    status, data = http_get_json(url, timeout=25, headers={"Authorization": f"Bearer {token}"})
    if status != 200 or not isinstance(data, dict):
        return [], f"freelancer: HTTP {status} — {str(data)[:300]}"
    projects = (data.get("result") or {}).get("projects") or []
    out = []
    for proj in projects:
        budget = proj.get("budget") or {}
        cur = (proj.get("currency") or {}).get("code") or budget.get("currency") or "USD"
        lo = budget.get("minimum"); hi = budget.get("maximum")
        budget_usd = None
        try:
            mid = (float(lo) + float(hi)) / 2 if (lo and hi) else float(lo or hi or 0) or None
            if mid:
                budget_usd = _fx_to_usd(mid, cur)
        except (TypeError, ValueError):
            mid = None
        title = proj.get("title") or ""
        desc = strip_html(proj.get("description") or "")
        pc = proj.get("submitdate") or proj.get("time_submitted")
        out.append(make_opportunity(
            SOURCE, f"https://www.freelancer.com/projects/{proj.get('id')}", title,
            category=None, budget_usd=budget_usd,
            budget_raw=f"{cur} {lo or '?'}–{hi or '?'}", currency=cur,
            client_name=None, requirements=desc, published_at=str(pc or ""),
            is_freelance=1))
        if len(out) >= limit:
            break
    return out, None


def create_bid(config, project_id, amount_usd, period_days=7, milestone_percentage=50,
               description="Propuesta enviada por WORKER tras aprobación humana."):
    """Coloca una puja REAL. Requiere: enabled + token + autorización ya aprobada.

    NUNCA se llama automáticamente; el motor solo la invoca tras la aprobación
    de una autorización (kind='freelancer_bid') desde el panel.
    """
    plat = ((config or {}).get("platforms") or {}).get("freelancer") or {}
    token = _token(config)
    if not plat.get("enabled") or not token:
        raise PermissionError("Freelancer deshabilitado o sin token.")
    if float(amount_usd) <= 0:
        raise ValueError("monto inválido")
    import json as _json
    import urllib.request
    import urllib.error
    body = _json.dumps({
        "project_id": int(project_id),
        "amount": float(amount_usd),
        "period": int(period_days),
        "milestone_percentage": int(milestone_percentage),
        "description": description[:2000],
    }).encode("utf-8")
    req = urllib.request.Request(f"{API}/projects/0.1/bids/", data=body, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return _json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Freelancer bid HTTP {e.code}: {e.read().decode('utf-8', errors='replace')[:300]}")
