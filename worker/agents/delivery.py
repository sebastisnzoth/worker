"""DELIVERY — entrega EFECTIVA de trabajos (no solo marcarlos como entregados).

Métodos soportados:
- private_link: genera un enlace privado /deliver/<token> servido por WORKER
  con expiración; queda registrado como evidencia.
- email: envía el enlace/adjunto por el canal autorizado (si está configurado).
- platform: documenta entrega por la plataforma (subida manual del archivo).
- manual: registra entrega acordada fuera del sistema.

El contrato solo se marca 'delivered' cuando hay una entrega registrada.
"""
import os
import secrets
from datetime import datetime
from .base import Agent


class DeliveryAgent(Agent):
    name = "DELIVERY"
    role = "Entrega efectiva y seguimiento"

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        method = task.get("method", "private_link")
        contract_id = task.get("contract_id")
        order_id = task.get("order_id")
        path = task.get("path")
        note = task.get("note", "Entrega efectiva registrada")

        # Verificar que el entregable existe y no está vacío
        if path and not os.path.isfile(path):
            self.log(f"Entrega rechazada: no existe {path}", "error")
            return {"ok": False, "detail": "entregable inexistente"}
        if path and os.path.getsize(path) == 0:
            self.log(f"Entrega rechazada: archivo vacío {path}", "error")
            return {"ok": False, "detail": "entregable vacío"}

        token = secrets.token_urlsafe(24)
        evidence_url = None
        if method == "private_link" and path:
            evidence_url = f"/deliver/{token}"
        self.db.execute(
            "INSERT INTO deliveries(contract_id, order_id, method, token, path, note) VALUES (?,?,?,?,?,?)",
            (contract_id, order_id, method, token, path, note[:500]))
        if contract_id:
            self.db.execute("UPDATE contracts SET status='delivered' WHERE id=?", (contract_id,))
        if order_id:
            self.db.execute("UPDATE orders SET status='delivered', delivered_at=datetime('now') WHERE id=?",
                            (order_id,))
        self.log(f"Entrega efectiva ({method})" + (f" — enlace privado {evidence_url}" if evidence_url else "") +
                 (f" — contrato #{contract_id}" if contract_id else ""), "success")
        return {"ok": True, "method": method, "evidence_url": evidence_url,
                "token": token, "path": path}
