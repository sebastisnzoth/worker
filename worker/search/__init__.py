"""Registro de conectores, deduplicación y verificación."""
import time
import urllib.request

from . import remoteok, remotive, arbeitnow, weworkremotely, upwork, freelancer, workana, osm
from ..search.base import USER_AGENT

CONNECTORS = {
    "remotive": remotive,
    "remoteok": remoteok,
    "arbeitnow": arbeitnow,
    "weworkremotely": weworkremotely,
    "freelancer": freelancer,   # API oficial (requiere token)
    "upwork": upwork,           # API oficial (requiere permisos)
    "workana": workana,         # sin API pública — manual + guía
}

# Fuentes que devuelven empleo convencional, no proyectos freelance
EMPLOYMENT_SOURCES = {"remoteok", "remotive", "arbeitnow", "weworkremotely"}


def run_search(config, enabled_only=True):
    """Ejecuta todos los conectores habilitados.

    Devuelve (opportunities, errors, sources_consulted) — jamás inventa datos.
    """
    platforms = (config or {}).get("platforms", {})
    opps, errors, consulted = [], [], []
    for name, module in CONNECTORS.items():
        cfg = platforms.get(name, {})
        if enabled_only and not cfg.get("enabled", True):
            continue
        consulted.append(name)
        try:
            found, err = module.fetch(config)
            opps.extend(found)
            if err:
                errors.append({"source": name, "error": err})
        except Exception as e:  # un conector roto no detiene a los demás
            errors.append({"source": name, "error": f"excepción: {e}"})
    # Dedupe por source_id global (mismo aviso republicado)
    seen, unique = {}, []
    for o in opps:
        key = o.get("source_id")
        if key in seen:
            continue
        seen[key] = True
        unique.append(o)
    return unique, errors, consulted


def verify_opportunity(url, timeout=12):
    """Comprueba que la URL original sigue viva (HEAD/GET ligero)."""
    try:
        req = urllib.request.Request(url, method="HEAD",
                                     headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status < 400, resp.status
    except Exception:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                resp.read(512)
                return resp.status < 400, resp.status
        except Exception as e:
            return False, str(e)
