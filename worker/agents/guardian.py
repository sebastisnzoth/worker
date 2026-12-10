"""GUARDIAN — seguridad, permisos y cumplimiento.

Auditoría del sistema: parada de emergencia, operaciones bloqueadas,
presupuesto, autorizaciones pendientes, y salud general.
"""
import os
from .base import Agent
from ..security import EMERGENCY_FILE


class GuardianAgent(Agent):
    name = "GUARDIAN"
    role = "Seguridad y cumplimiento"

    def run(self, task=None):
        report = {
            "emergency_stop": self.guard.emergency_active(),
            "budget_max_usd": self.guard.budget_max_usd,
            "budget_remaining_usd": round(self.guard.budget_remaining_usd, 2),
            "pending_authorizations": self.db.query_one(
                "SELECT COUNT(*) c FROM authorizations WHERE status='pending'")["c"],
            "failed_jobs_24h": self.db.query_one(
                "SELECT COUNT(*) c FROM jobs WHERE status='failed' AND created_at > datetime('now','-1 day')"
            )["c"],
            "llm_calls_today": self.db.query_one(
                "SELECT COALESCE(SUM(calls),0) c FROM llm_usage WHERE created_at > datetime('now','-1 day')"
            )["c"],
        }
        issues = []
        if report["emergency_stop"]:
            issues.append("Parada de emergencia ACTIVA")
        if report["pending_authorizations"]:
            issues.append(f"{report['pending_authorizations']} autorizaciones esperando decisión")
        if report["failed_jobs_24h"]:
            issues.append(f"{report['failed_jobs_24h']} tareas fallidas en 24h")
        report["issues"] = issues
        level = "warn" if issues else "success"
        self.log("Auditoría: " + ("; ".join(issues) if issues else "sistema en orden"), level)
        return report
