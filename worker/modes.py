"""Modos de operación comercial de WORKER.

- supervised  (BOSS presente): el sistema propone; vos aprobás todo. DEFAULT.
- autonomous  (baja supervisión): ejecuta acciones comerciales PERMITIDAS por
  política sin instrucciones permanentes. Todo lo que exceda la política
  (contratos sobre max_contract_usd, gastos, bajo el piso de precio, refunds,
  plataformas no autorizadas) sigue requiriendo aprobación humana.
- paused      (pausa de seguridad comercial): ningún agente toma acciones
  comerciales; solo diagnóstico/auditoría GUARDIAN y FINANCE.

La parada de emergencia (data/EMERGENCY_STOP) manda sobre cualquiera de estos.
El presupuesto USD 0 manda sobre cualquiera de estos.
"""
MODES = ("supervised", "autonomous", "paused")

# Acciones que autonomy PUEDE hacer sola dentro de políticas.
AUTONOMOUS_ACTIONS = {
    "send_proposal",        # si la plataforma permite postular sin pago y la política pasa
    "place_platform_bid",   # Freelancer con token + política OK (costo USD 0)
    "send_email",           # 1:1 dentro de daily_cap, sin auto_send global salvo config
    "advance_order",        # transiciones de pedidos cuando el PAGO está verificado
    "create_order",         # crear pedido pending_payment tras aceptación
    "build_deliverable",    # producir entregables contratados
    "deliver_order",        # entrega con evidencia registrada
    "poll_payments",        # consultar APIs de pago (solo lectura)
    "import_cloud_orders",  # traer pedidos del portal HTTPS (solo lectura+insert local)
}

HUMAN_ALWAYS = {
    "spend_money", "refund", "below_floor_price", "above_max_contract",
    "delete_data", "publish_portal", "enable_production_finance",
    "send_bulk_email", "change_mode", "surpass_daily_cap",
}


def get_mode(config):
    mode = str((config or {}).get("operation_mode", "supervised")).lower()
    return mode if mode in MODES else "supervised"


def is_paused(config):
    return get_mode(config) == "paused"


def is_autonomous(config):
    return get_mode(config) == "autonomous"


def allows(config, action):
    """True si la acción puede ejecutarse sin intervención humana."""
    mode = get_mode(config)
    if mode == "paused":
        return False
    if mode == "supervised":
        return action in ("poll_payments", "import_cloud_orders")  # solo lecturas seguras
    return action in AUTONOMOUS_ACTIONS


def describe(config):
    mode = get_mode(config)
    return {
        "mode": mode,
        "paused": mode == "paused",
        "autonomous": mode == "autonomous",
        "supervised": mode == "supervised",
        "budget_usd": (config or {}).get("budget_max_usd", 0),
        "max_contract_usd": (config or {}).get("max_contract_usd", 5000),
        "human_always_required": sorted(HUMAN_ALWAYS),
    }
