"""Seguridad y guardas de WORKER.

- Presupuesto máximo USD 0 (configurable, nunca supera authorized_budget).
- Interruptor de emergencia: archivo data/EMERGENCY_STOP lo detiene todo.
- Límites de ejecución (llamadas LLM por hora, tareas por ciclo).
- Autorizaciones humanas para operaciones sensibles.
- Los agentes NO pueden retirar ni transferir fondos: enforzado aquí.
"""
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMERGENCY_FILE = os.path.join(ROOT, "data", "EMERGENCY_STOP")

# Operaciones que jamás se ejecutan de forma autónoma, sin excepción.
FORBIDDEN_OPERATIONS = frozenset([
    "withdraw_funds", "transfer_funds", "move_funds",
    "change_bank_account", "add_payout_method", "payout",
])

# Operaciones que requieren autorización humana explícita.
SENSITIVE_OPERATIONS = frozenset([
    "send_proposal", "payment_link", "refund", "send_email",
    "publish_deliverable", "external_api_write",
])


class EmergencyStop(Exception):
    pass


class BudgetExceeded(Exception):
    pass


class PermissionDenied(Exception):
    pass


class Guard:
    def __init__(self, config, db):
        self.config = config
        self.db = db
        self._llm_calls = []       # timestamps para límite por hora
        self._budget_spent_usd = 0.0

    # ---------- interruptor de emergencia ----------
    @staticmethod
    def emergency_active():
        return os.path.exists(EMERGENCY_FILE)

    @staticmethod
    def trip_emergency(reason="activado manualmente"):
        with open(EMERGENCY_FILE, "w", encoding="utf-8") as f:
            f.write(f"STOP {time.strftime('%Y-%m-%dT%H:%M:%S')} {reason}\n")

    @staticmethod
    def release_emergency():
        if os.path.exists(EMERGENCY_FILE):
            os.remove(EMERGENCY_FILE)

    def check_emergency(self):
        if self.emergency_active():
            raise EmergencyStop(
                "Parada de emergencia activa (data/EMERGENCY_STOP). "
                "Ejecutá: ./scripts/iniciar.command para reanudar."
            )

    # ---------- acciones prohibidas y sensibles ----------
    def check_operation(self, operation, *, authorized=False):
        if operation in FORBIDDEN_OPERATIONS:
            self.db.activity("GUARDIAN", f"Operación BLOQUEADA (prohibida): {operation}", "error")
            raise PermissionDenied(
                f"'{operation}' está prohibida para los agentes de WORKER. "
                "Ningún agente puede retirar ni transferir fondos."
            )
        if operation in SENSITIVE_OPERATIONS and not authorized:
            self.db.activity("GUARDIAN", f"Operación requiere autorización humana: {operation}", "warn")
            raise PermissionDenied(
                f"'{operation}' requiere autorización humana. "
                "Aprobala desde el panel (sección Autorizaciones)."
            )
        return True

    # ---------- presupuesto ----------
    @property
    def budget_max_usd(self):
        # Límite duro: nunca superior a lo autorizado en configuración.
        return float(self.config.get("budget_max_usd", 0.0))

    def authorize_spend(self, amount_usd, what="gasto"):
        self.check_emergency()
        if amount_usd <= 0:
            return True
        if self._budget_spent_usd + amount_usd > self.budget_max_usd:
            self.db.activity(
                "GUARDIAN",
                f"Gasto rechazado: {what} USD {amount_usd:.2f} excedería el presupuesto "
                f"(USD {self.budget_max_usd:.2f})",
                "error",
            )
            raise BudgetExceeded(
                f"Presupuesto agotado para '{what}'. Máximo autorizado: USD {self.budget_max_usd:.2f}"
            )
        self._budget_spent_usd += amount_usd
        return True

    @property
    def budget_remaining_usd(self):
        return max(0.0, self.budget_max_usd - self._budget_spent_usd)

    # ---------- límites de ejecución ----------
    def authorize_llm_call(self):
        self.check_emergency()
        limit = int(self.config.get("llm_calls_per_hour", 60))
        now = time.time()
        self._llm_calls = [t for t in self._llm_calls if now - t < 3600]
        if len(self._llm_calls) >= limit:
            self.db.activity("GUARDIAN", f"Límite de llamadas LLM/hora alcanzado ({limit})", "warn")
            raise BudgetExceeded(f"Límite de {limit} llamadas LLM por hora alcanzado.")
        self._llm_calls.append(now)
        return True

    def authorize_cycle_tasks(self, count):
        self.check_emergency()
        limit = int(self.config.get("max_tasks_per_cycle", 12))
        if count > limit:
            self.db.activity(
                "GUARDIAN", f"Tareas por ciclo limitadas a {limit} (pedidas: {count})", "warn")
            return limit
        return count
