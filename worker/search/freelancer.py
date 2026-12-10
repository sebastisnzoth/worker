"""Conector Freelancer.com — API OFICIAL completa.

Documentación: https://developers.freelancer.com/
Base: https://www.freelancer.com/api (producción) o https://www.freelancer-sandbox.com/api (sandbox)
Autenticación oficial (SDK freelancer-sdk-python): header `Freelancer-OAuth-V1: <token>`
(verificado contra el código del SDK oficial y la auditoría de yennanliu/agent_auto_system #141).

Token: https://accounts.freelancer.com/settings/develop (producción) o
https://accounts.freelancer-sandbox.com/settings/develop (sandbox, recomendado para probar).
Token personal válido ~30 días; también apps OAuth2 con scopes basic + fln:user_information
(/self) y basic + fln:project_manage (pujas).

Implementa:
- validate_token(): GET /users/0.1/self — diagnóstico real de la credencial (id, username, pujas restantes si el scope lo permite)
- fetch_active_projects(): GET /projects/0.1/projects/active — búsqueda real
- create_bid(): POST /projects/0.1/bids/ — body project_id, bidder_id, amount, period, milestone_percentage, description

Entorno: platforms.freelancer.sandbox=true → freelancer-sandbox.com (default en config.json: seguro probar).
Sin token: se reporta honestamente y no se devuelve ningún dato inventado.

AVISO HONESTO: los docs de Freelancer listan "Automatic Bidders" en la integración
prohibida, con excepciones a veces para herramientas internas. WORKER NUNCA postula
sin tu aprobación explícita (panel/CLI) y respeta cupo diario + plazos del free tier
(pujas gratis por membresía; las adicionales cuestan dinero → USD 0 hasta que autorices).
"""
import os
import urllib.parse

from .base import http_get_json, make_opportunity, strip_html
from ..rates import get_rates

SOURCE = "freelancer"
API_PROD = "https://www.freelancer.com/api"
API_SANDBOX = "https://www.freelancer-sandbox.com/api"
API = API_PROD  # compat: módulos que importan API usan producción; _base(config) decide


def _plat(config):
    return ((config or {}).get("platforms") or {}).get("freelancer") or {}


def _base(config):
    return API_SANDBOX if bool(_plat(config).get("sandbox", False)) else API_PROD


def _headers(token):
    # SDK oficial: header Freelancer-OAuth-V1 (NO Bearer)
    return {"Freelancer-OAuth-V1": token}

# Monedas que Freelancer suele devolver → conversión a USD vía Frankfurter cuando sea posible
_FRANKFURTER = "https://api.frankfurter.app/latest?from={cur}&to=USD"
_fx_cache = {}


def _token(config):
    plat = _plat(config)
    return (os.environ.get("WORKER_FREELANCER_TOKEN") or plat.get("api_key")
            or plat.get("api_token") or "")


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
    # Proyección completa primero; si el scope no alcanza, caemos a /self mínimo
    status, data = http_get_json(f"{_base(config)}/users/0.1/self?status,membership_details,limited_account",
                                 timeout=20, headers=_headers(token))
    if status != 200:
        status, data = http_get_json(f"{_base(config)}/users/0.1/self",
                                     timeout=20, headers=_headers(token))
    if status == 200 and isinstance(data, dict):
        user = (data.get("result") or {})
        limited = user.get("limited_account") if isinstance(user.get("limited_account"), dict) else {}
        membership = user.get("membership_details") if isinstance(user.get("membership_details"), dict) else {}
        out = {"ok": True, "detail": "token válido",
               "sandbox": bool(_base(config) == API_SANDBOX),
               "user": {"id": user.get("id"), "username": user.get("username"),
                        "role": user.get("role"),
                        "email_verified": (user.get("status") or {}).get("email", {}).get("verified") if isinstance(user.get("status"), dict) else None}}
        if limited:
            out["user"]["restricted"] = limited.get("restricted")
        if membership:
            bid_limit = membership.get("bid_limit")
            if bid_limit is not None:
                out["user"]["bid_limit"] = bid_limit
        if isinstance(user.get("bids_remaining"), int):
            out["user"]["bids_remaining"] = user["bids_remaining"]
        return out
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
    url = f"{_base(config)}/projects/0.1/projects/active?" + urllib.parse.urlencode(params)
    status, data = http_get_json(url, timeout=25, headers=_headers(token))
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
    plat = _plat(config)
    token = _token(config)
    if not plat.get("enabled") or not token:
        raise PermissionError("Freelancer deshabilitado o sin token.")
    if float(amount_usd) <= 0:
        raise ValueError("monto inválido")
    import json as _json
    import urllib.request
    import urllib.error
    who = validate_token(config)
    if not who.get("ok"):
        raise PermissionError(f"token Freelancer inválido: {who.get('detail')}")
    bidder_id = (who.get("user") or {}).get("id")
    if not bidder_id:
        raise PermissionError("no se pudo resolver bidder_id (/users/0.1/self sin id)")
    body = _json.dumps({
        "project_id": int(project_id),
        "bidder_id": int(bidder_id),
        "amount": float(amount_usd),
        "period": int(period_days),
        "milestone_percentage": int(milestone_percentage),
        "description": (description or "")[:1500],
    }).encode("utf-8")
    req = urllib.request.Request(f"{_base(config)}/projects/0.1/bids/", data=body, method="POST")
    req.add_header("Freelancer-OAuth-V1", token)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return _json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Freelancer bid HTTP {e.code}: {e.read().decode('utf-8', errors='replace')[:300]}")
