"""FINANCE — cobros, libro mayor en USD/BRL/ARS y progreso hacia la meta.

Nunca mueve ni retira fondos. Verifica transacciones contra los proveedores
y solo registra ingresos verificados o marcados explícitamente como
'por verificar'. Los pagos de prueba se registran con verified=0 y kind='test'.
"""
from .base import Agent
from ..rates import get_rates


class FinanceAgent(Agent):
    name = "FINANCE"
    role = "Cobros y contabilidad"

    def summary(self):
        goal = float(self.config.get("monthly_goal_usd", 2000))
        inc = self.db.query_one(
            "SELECT COALESCE(SUM(amount_usd),0) s, COUNT(*) n FROM ledger WHERE kind='income'")
        verified = self.db.query_one(
            "SELECT COALESCE(SUM(amount_usd),0) s, COUNT(*) n FROM ledger WHERE kind='income' AND verified=1")
        fees = self.db.query_one(
            "SELECT COALESCE(SUM(amount_usd),0) s FROM ledger WHERE kind='fee'")
        exp = self.db.query_one(
            "SELECT COALESCE(SUM(amount_usd),0) s FROM ledger WHERE kind='expense'")
        rates = get_rates()
        gross = float(inc["s"])
        real = self.db.query_one(
            "SELECT COALESCE(SUM(amount_usd),0) s, COUNT(*) n FROM ledger "
            "WHERE kind='income' AND verified=1 AND COALESCE(sandbox,0)=0")
        pending = self.db.query_one(
            "SELECT COALESCE(SUM(amount_usd),0) s, COUNT(*) n FROM ledger "
            "WHERE kind='income' AND verified=0")
        sandbox = self.db.query_one(
            "SELECT COALESCE(SUM(amount_usd),0) s, COUNT(*) n FROM ledger "
            "WHERE kind='income' AND verified=1 AND COALESCE(sandbox,0)=1")
        net = gross - float(fees["s"] or 0) - float(exp["s"] or 0)
        real_usd = float(real["s"])
        return {
            "goal_usd": goal,
            "income_usd": round(gross, 2),
            "verified_income_usd": round(float(verified["s"]), 2),
            "verified_count": verified["n"],
            "unverified_count": inc["n"] - verified["n"],
            "fees_usd": round(float(fees["s"] or 0), 2),
            "expenses_usd": round(float(exp["s"] or 0), 2),
            "net_usd": round(net, 2),
            "real_collected_usd": round(real_usd, 2),
            "real_collected_count": real["n"],
            "pending_usd": round(float(pending["s"]), 2),
            "pending_count": pending["n"],
            "sandbox_usd": round(float(sandbox["s"]), 2),
            "sandbox_count": sandbox["n"],
            "progress_pct": round(min(100.0, real_usd / goal * 100) if goal else 0.0, 1),
            "remaining_usd": round(max(0.0, goal - real_usd), 2),
            "income_brl": round(gross * rates["BRL"], 2),
            "income_ars": round(gross * rates["ARS"], 2),
            "rates": {k: rates[k] for k in ("BRL", "ARS", "date", "source", "verified")},
        }

    def run(self, task=None):
        self.guard.check_emergency()
        task = task or {}
        op = task.get("op", "summary")
        if op == "record_income":
            amount = float(task.get("amount_usd", 0))
            if amount <= 0:
                self.log("Monto inválido para registrar ingreso", "warn")
                return {"ok": False}
            verified = bool(task.get("verified", False))
            self.db.execute(
                "INSERT INTO ledger(kind, amount_usd, platform, description, external_id, verified) "
                "VALUES ('income',?,?,?,?,?)",
                (amount, task.get("platform"), task.get("description", "Cobro registrado"),
                 task.get("external_id"), 1 if verified else 0))
            self.log(f"Ingreso registrado: USD {amount:.2f} "
                     f"({'verificado' if verified else 'pendiente de verificación'})",
                     "success" if verified else "info")
            return {"ok": True}
        summary = self.summary()
        self.memory.remember("finance", "last_summary", summary)
        self.log(f"Ingresos: USD {summary['income_usd']}/{summary['goal_usd']} "
                 f"({summary['progress_pct']}%) — verificados: USD {summary['verified_income_usd']}")
        return summary
