"""DELIVERY — entrega al cliente y seguimiento del estado."""
from datetime import datetime
from .base import Agent


class DeliveryAgent(Agent):
    name = "DELIVERY"
    role = "Entrega y seguimiento"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        contract_id = task.get("contract_id")
        note = task.get("note", "Entrega enviada al cliente")
        if contract_id:
            self.db.execute(
                "UPDATE contracts SET status='delivered' WHERE id=? AND status='active'",
                (contract_id,))
            self.log(f"Contrato #{contract_id} marcado como entregado", "success")
            return {"contract_id": contract_id, "status": "delivered"}
        # Registrar entrega genérica (p.ej. documento enviado por email)
        self.memory.remember("delivery", f"delivery_{datetime.now().strftime('%Y%m%d%H%M%S')}", note)
        self.log(f"Entrega registrada: {note}", "success")
        return {"status": "recorded", "note": note}
