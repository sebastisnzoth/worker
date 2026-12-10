"""Política de autorización de contratos y gastos — enforced por GUARDIAN/SALES.

Nada de contratos fuera de política: monto máximo por contrato (config
`max_contract_usd`, por defecto USD 5.000) y mínimo comercial (min_budget_usd).
Si un contrato supera el máximo → queda como autorización pendiente, no se crea.
"""
DEFAULT_MAX_CONTRACT_USD = 5000.0


def authorize_contract(amount_usd, config):
    try:
        amount = float(amount_usd)
    except (TypeError, ValueError):
        return {"ok": False, "reason": "monto inválido"}
    if amount <= 0:
        return {"ok": False, "reason": "monto negativo o cero"}
    max_contract = float((config or {}).get("max_contract_usd", DEFAULT_MAX_CONTRACT_USD))
    if amount > max_contract:
        return {"ok": False, "reason": f"supera el máximo autorizado por contrato (USD {max_contract:.0f})",
                "requires_authorization": True}
    return {"ok": True}
