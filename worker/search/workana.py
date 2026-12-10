"""Conector Workana — no existe API pública oficial de búsqueda.

Workana no ofrece API abierta; automatizar su web viola sus Términos de
Servicio. WORKER por lo tanto:
- registra honestamente que Workana requiere gestión dentro de la cuenta
  del usuario (búsqueda manual o API privada si Workana se la otorga),
- y NO fabrica ni raspa oportunidades.
Si en el futuro Workana otorga acceso, este módulo pasa a llamarlo con
platforms.workana.api_key.
"""
SOURCE = "workana"


def fetch(config=None, query_terms=None, limit=20):
    plat = ((config or {}).get("platforms") or {}).get("workana") or {}
    if plat.get("api_key"):
        return [], ("workana: token presente; la integración con la API privada de Workana "
                    "queda pendiente de contrato con Workana.")
    return [], ("workana: sin API pública. Requiere ingresar a tu cuenta en workana.com y "
                "buscar allí; WORKER prepara la propuesta y vos la enviás. "
                "WORKER no raspa Workana (viola sus Términos de Servicio).")
