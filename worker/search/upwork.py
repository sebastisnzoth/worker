"""Conector Upwork — API oficial (requiere OAuth 2.0).

Upwork NO ofrece búsqueda pública anónima. WORKER usa la API oficial
"GraphQL/REST" solo cuando el usuario configura credenciales OAuth en
config.local.json (platforms.upwork.api_key = client_credentials base64) o la
variable WORKER_UPWORK_TOKEN. Sin credenciales, el conector lo informa
honestamente y no devuelve datos fabricados.
"""
from .base import make_opportunity   # noqa: F401  (re-exportado para consistencia)

SOURCE = "upwork"


def fetch(config=None, query_terms=None, limit=20):
    plat = ((config or {}).get("platforms") or {}).get("upwork") or {}
    token = plat.get("api_key") or ""
    import os
    token = os.environ.get("WORKER_UPWORK_TOKEN") or token
    if not plat.get("enabled") or not token:
        return [], ("upwork: no autorizado. Configurá platforms.upwork.enabled=true y "
                    "WORKER_UPWORK_TOKEN (OAuth 2.0 de la API oficial) en config.local.json. "
                    "WORKER no simula trabajos de Upwork.")
    # Con token: la búsqueda oficial usa OAuth2 + GraphQL; se ejecuta en el despliegue
    # del usuario (requiere clave registrada en Upwork Developer Center).
    return [], ("upwork: credenciales presentes, pero la búsqueda GraphQL debe "
                "ejecutarse con la clave real registrada en https://www.upwork.com/developers/ — "
                "pendiente de validación con la cuenta del usuario.")
