"""Configuración de WORKER.

Lee config.json; los secretos NUNCA se guardan en config.json sino en
config.local.json (gitignored) o variables de entorno.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "config.json")
LOCAL_CONFIG_PATH = os.path.join(ROOT, "config.local.json")

DEFAULTS = {
    "system_name": "WORKER",
    "monthly_goal_usd": 2000.0,
    "budget_max_usd": 0.0,          # presupuesto inicial obligatorio: USD 0
    "llm_calls_per_hour": 60,
    "max_tasks_per_cycle": 12,
    "cycle_sleep_seconds": 300,
    "search_interval_minutes": 30,
    "auto_send_proposals": False,   # siempre requieren aprobación humana
    "languages": ["es", "pt", "en"],
    "skills": ["redacción", "contenido web", "procesamiento de datos", "excel",
               "asistente virtual", "traducción", "redes sociales"],
    "hourly_rate_usd": 18.0,
    "min_budget_usd": 50.0,
    "freellmapi": {
        "base_url": "http://127.0.0.1:3001/v1",
        "api_key": "",               # se completa en config.local.json o env WORKER_LLM_API_KEY
        "preferred_models": [],      # vacío = selección automática de modelos gratuitos
        "timeout_seconds": 60,
        "max_consumption_per_cycle": 15,
    },
    "payments": {
        "currency_accounts": ["USD", "BRL", "ARS"],
        "providers_enabled": [],      # se habilitan al conectar sandbox/producción
        "mercadopago": {"enabled": False, "access_token": "", "webhook_secret": "", "sandbox": True},
        "stripe": {"enabled": False, "secret_key": "", "webhook_secret": "", "sandbox": True},
        "paypal": {"enabled": False, "client_id": "", "client_secret": "", "webhook_id": "", "sandbox": True},
    },
    "platforms": {
        "workana": {"enabled": True, "api_key": "", "note": "Búsqueda pública; envío requiere cuenta y autorización"},
        "upwork": {"enabled": False, "api_key": "", "note": "Requiere OAuth oficial de Upwork"},
        "fiverr": {"enabled": False, "api_key": "", "note": "Sin API pública de búsqueda; gigs vía web"},
        "freelancer": {"enabled": False, "api_key": "", "note": "Requiere token OAuth2 de Freelancer"},
        "remoteok": {"enabled": True},
        "remotive": {"enabled": True},
        "arbeitnow": {"enabled": True},
    },
}


def _deep_merge(base, override):
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config():
    cfg = json.loads(json.dumps(DEFAULTS))  # copia profunda
    for path in (CONFIG_PATH, LOCAL_CONFIG_PATH):
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                cfg = _deep_merge(cfg, json.load(f))
    # Variables de entorno para secretos
    env_llm = os.environ.get("WORKER_LLM_API_KEY")
    if env_llm:
        cfg.setdefault("freellmapi", {})["api_key"] = env_llm
    for provider, var in (("stripe", "WORKER_STRIPE_SECRET"),
                          ("mercadopago", "WORKER_MP_TOKEN"),
                          ("paypal", "WORKER_PAYPAL_SECRET")):
        env_val = os.environ.get(var)
        if env_val:
            cfg.setdefault("payments", {}).setdefault(provider, {})["enabled"] = True
    return cfg


def save_local_config(updates):
    """Guarda secretos SOLO en config.local.json (nunca en config.json ni en git)."""
    current = {}
    if os.path.exists(LOCAL_CONFIG_PATH):
        with open(LOCAL_CONFIG_PATH, "r", encoding="utf-8") as f:
            current = json.load(f)
    merged = _deep_merge(current, updates)
    with open(LOCAL_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
    return LOCAL_CONFIG_PATH
