"""Cotizaciones reales USD → BRL, ARS.

Fuente primaria: Frankfurter (https://www.frankfurter.app) — API pública,
sin clave, datos del Banco Central Europeo. Se cachea 12 h en
data/.cache_rates.json con fecha y fuente explícitas.

Si no hay red, se usa la última caché válida; si no existe, un valor de
referencia claramente marcado como NO VERIFICADO (nunca inventado en silencio).
"""
import json
import os
import time
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_FILE = os.path.join(ROOT, "data", ".cache_rates.json")
FRANKFURTER_URL = "https://api.frankfurter.app/latest?from=USD&to=BRL,ARS"
CACHE_MAX_AGE_SECONDS = 12 * 3600

# Solo se usan si no hay red ni caché — siempre rotulados como no verificados.
FALLBACK_REFERENCE = {"BRL": 5.20, "ARS": 1000.0}


def _read_cache():
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write_cache(rates):
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(rates, f)


def get_rates(force_refresh=False, timeout=8):
    """Devuelve dict con BRL, ARS, date, source, verified (bool)."""
    cache = _read_cache()
    if not force_refresh and cache:
        age = time.time() - cache.get("fetched_at_epoch", 0)
        if age < CACHE_MAX_AGE_SECONDS:
            return {**cache, "from_cache": True}
    try:
        req = urllib.request.Request(FRANKFURTER_URL, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        rates = {
            "BRL": float(data["rates"]["BRL"]),
            "ARS": float(data["rates"]["ARS"]),
            "date": data.get("date", time.strftime("%Y-%m-%d")),
            "source": "frankfurter.app (Banco Central Europeo)",
            "verified": True,
            "fetched_at_epoch": time.time(),
            "from_cache": False,
        }
        _write_cache(rates)
        return rates
    except Exception as e:
        if cache:
            return {**cache, "from_cache": True,
                    "warning": f"Sin red ({e}); cotización cacheada del {cache.get('date')}"}
        return {
            **FALLBACK_REFERENCE,
            "date": time.strftime("%Y-%m-%d"),
            "source": "valor de referencia local NO VERIFICADO (sin red ni caché)",
            "verified": False,
            "from_cache": False,
            "warning": f"No se pudo contactar frankfurter.app: {e}",
        }


def convert_usd(amount_usd, rates=None):
    rates = rates or get_rates()
    return {
        "USD": round(float(amount_usd), 2),
        "BRL": round(float(amount_usd) * rates["BRL"], 2),
        "ARS": round(float(amount_usd) * rates["ARS"], 2),
        "rates_date": rates.get("date"),
        "rates_source": rates.get("source"),
        "rates_verified": bool(rates.get("verified")),
    }
