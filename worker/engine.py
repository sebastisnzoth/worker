"""Motor autónomo de WORKER: ciclo buscar → evaluar → proponer → entregar.

- Modo ciclo: ejecuta una vez (ideal para cron/launchd cada N minutos).
- Modo demonio: corre indefinidamente hasta parada de emergencia.
- Toda operación pasa por el Guard (presupuesto USD 0 por defecto).
- Los agentes comparten memoria (SQLite) y cola de trabajos.
"""
import json
import os
import time
import traceback

from .config import load_config
from .db import Database
from .memory import Memory
from .queue import JobQueue
from .llm import FreeLLMClient
from .security import Guard, EmergencyStop, BudgetExceeded
from .agents import REGISTRY
from . import search, modes


class Engine:
    def __init__(self, config=None, db=None):
        self.config = config or load_config()
        self.db = db or Database()
        self.memory = Memory(self.db)
        self.guard = Guard(self.config, self.db)
        self.llm = FreeLLMClient(self.config, db=self.db, guard=self.guard)
        self.queue = JobQueue(self.db)
        stale = self.queue.requeue_stale_running()
        if stale:
            self.db.activity("ENGINE", f"Recuperadas {stale} tareas interrumpidas tras corte", "warn")
        self.agents = {name: cls(self.db, self.memory, self.llm, self.guard, self.config)
                       for name, cls in REGISTRY.items()}

    # ---------------------------------------------------------- ciclo
    def run_cycle(self, drain_queue=True):
        started = time.time()
        self.guard.check_emergency()
        self.llm.begin_cycle()
        result = {"started_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "steps": [],
                  "mode": modes.get_mode(self.config)}
        # Pausa comercial: solo auditoría/diagnóstico, cero acciones comerciales
        if modes.is_paused(self.config):
            result["steps"].append({"agent": "GUARDIAN", "output": self.agents["GUARDIAN"].run()})
            result["finance"] = self.agents["FINANCE"].run()
            result["paused"] = True
            result["duration_seconds"] = round(time.time() - started, 2)
            self._write_heartbeat()
            self.db.activity("ENGINE", "Modo PAUSADO: ciclo solo diagnóstico, sin acciones comerciales", "warn")
            return result

        # 1) GUARDIAN: auditoría previa
        result["steps"].append({"agent": "GUARDIAN", "output": self.agents["GUARDIAN"].run()})

        # 2) Pasadas: CEO decide → agentes ejecutan. En cadena porque cada
        #    agente deja trabajo listo para el siguiente (buscar → evaluar → proponer).
        for pass_no in range(4):
            ceo_out = self.agents["CEO"].run({"allow_scout": pass_no == 0})
            result["steps"].append({"agent": "CEO", "pass": pass_no, "output": ceo_out})
            if not self._drain_queue(result, limit=int(self.config.get("max_tasks_per_cycle", 12))):
                break
            counts = self.db.query_one(
                "SELECT (SELECT COUNT(*) FROM opportunities WHERE status='new') new_opps,"
                " (SELECT COUNT(*) FROM opportunities WHERE status='scored') scored_opps")
            if counts["new_opps"] == 0 and counts["scored_opps"] == 0:
                break

        # Sidebar: sondeo de pagos (PayPal/Stripe/MP) — pagos realmente cobrados
        try:
            from .payment_poller import poll_once
            result["payment_poll"] = poll_once(self.config, self.db)
        except Exception as e:
            result["payment_poll"] = {"error": str(e)[:200]}
            self.db.activity("FINANCE", f"Sondeo de pagos falló: {e}", "error")

        # Sidebar: seguimientos comerciales vencidos (topes, bajas, sin duplicados)
        try:
            from .followup import process_due
            result["followups"] = process_due(self.config, self.db)
        except Exception as e:
            result["followups"] = {"error": str(e)[:200]}
            self.db.activity("MAILER", f"Seguimientos fallaron: {e}", "error")

        # Sidebar: captación directa — leads nuevos con email OSM (1:1, cupo diario)
        try:
            from .leads_outreach import process_new_leads
            result["lead_outreach"] = process_new_leads(self.config, self.db)
        except Exception as e:
            result["lead_outreach"] = {"error": str(e)[:200]}
            self.db.activity("HUNTER", f"Captación por email falló: {e}", "error")

        # Sidebar: postulaciones — propuestas aprobadas esperando envío + bloqueos
        try:
            from .bidding import approved_unsent, bids_today
            from .funnel import blockers as funnel_blockers
            from .search import freelancer as fl
            live = bool(((self.config or {}).get("bidding") or {}).get("live", False))
            result["bidding"] = {
                "live": live,
                "bids_today": bids_today(self.db),
                "approved_unsent": [r["proposal_id"] for r in approved_unsent(self.db, limit=10)],
                "sandbox": bool((((self.config or {}).get("platforms") or {}).get("freelancer") or {}).get("sandbox", False)),
                "blockers": funnel_blockers(self.config, self.db),
            }
            if result["bidding"]["approved_unsent"]:
                self.db.activity("CEO", f"Postulaciones aprobadas sin enviar: {result['bidding']['approved_unsent']} — resolver en el panel", "warn")
        except Exception as e:
            result["bidding"] = {"error": str(e)[:200]}
            self.db.activity("SALES", f"Reporte de postulaciones falló: {e}", "error")

        # Sidebar: pedidos del portal HTTPS (Supabase) — importación local
        try:
            from .cloud_orders import import_pending, is_configured
            if is_configured(self.config):
                result["cloud_orders"] = import_pending(self.config, self.db)
        except Exception as e:
            result["cloud_orders"] = {"error": str(e)[:200]}
            self.db.activity("PORTAL", f"Sondeo del portal falló: {e}", "error")

        # Sidebar: verificar disponibilidad de oportunidades ya halladas
        self._verify_sample(limit=3)

        # 4) FINANCE: snapshot de ingresos al final del ciclo
        result["finance"] = self.agents["FINANCE"].run()
        result["duration_seconds"] = round(time.time() - started, 2)
        self._write_heartbeat()
        self.memory.remember("engine", "last_cycle", {
            "at": result["started_at"],
            "duration_seconds": result["duration_seconds"],
            "finance_progress_pct": result["finance"].get("progress_pct"),
        })
        return result

    def _write_heartbeat(self):
        try:
            hb = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "data", ".heartbeat")
            with open(hb, "w") as f:
                f.write(time.strftime("%Y-%m-%dT%H:%M:%S"))
        except Exception:
            pass

    def run_forever(self, max_cycles=None):
        sleep_s = int(self.config.get("cycle_sleep_seconds", 300))
        pidfile = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "data", ".worker.pid")
        # Evitar instancias duplicadas
        try:
            if os.path.exists(pidfile):
                with open(pidfile) as f:
                    old_pid = int((f.read() or "0").strip() or "0")
                if old_pid > 0:
                    try:
                        os.kill(old_pid, 0)
                        self.db.activity("ENGINE", f"Ya hay un WORKER corriendo (pid {old_pid}); esta instancia no arranca", "warn")
                        return 0
                    except OSError:
                        pass  # proceso muerto; pisamos el pidfile
            os.makedirs(os.path.dirname(pidfile), exist_ok=True)
            with open(pidfile, "w") as f:
                f.write(str(os.getpid()))
        except Exception as e:
            self.db.activity("ENGINE", f"No se pudo gestionar pidfile: {e}", "warn")
        cycles = 0
        self.db.activity("ENGINE", f"WORKER iniciado (ciclo cada {sleep_s}s, concurrencia {self.config.get('max_concurrent_agents', 2)})", "success")
        try:
            while True:
                try:
                    if self.guard.emergency_active():
                        self.db.activity("ENGINE", "Parada de emergencia detectada; WORKER detenido", "warn")
                        break
                    self.run_cycle()
                    cycles += 1
                    if max_cycles and cycles >= max_cycles:
                        break
                    time.sleep(sleep_s)
                except EmergencyStop:
                    self.db.activity("ENGINE", "Parada de emergencia — ejecución abortada", "warn")
                    break
                except Exception as e:
                    self.db.activity("ENGINE", f"Error de ciclo: {e}", "error")
                    time.sleep(min(60, sleep_s))
        finally:
            try:
                if os.path.exists(pidfile):
                    os.remove(pidfile)
            except Exception:
                pass
        return cycles

    def enqueue_build(self, deliverable, topic=None, **kwargs):
        payload = {"deliverable": deliverable, "topic": topic, **kwargs}
        job_id = self.queue.enqueue("BUILDER", "build_deliverable", payload, priority=4)
        return job_id

    def _drain_queue(self, result, limit=12):
        """Procesa hasta `limit` tareas pendientes. True si quedan o hubo trabajo,
        False solo si no había nada que hacer en esta pasada."""
        if not getattr(self, "_drain_enabled", True):
            return False
        max_workers = max(1, int(self.config.get("max_concurrent_agents", 2)))
        jobs = []
        while len(jobs) < limit:
            job = self.queue.dequeue()
            if not job:
                break
            jobs.append(job)
        if not jobs:
            return False

        def work(job):
            agent = self.agents.get(job["agent"])
            if agent is None:
                self.queue.fail(job["id"], f"agente desconocido {job['agent']}")
                return {"agent": job["agent"], "task": job["kind"], "error": "agente desconocido"}
            try:
                payload = job["payload"] if isinstance(job["payload"], dict) else {}
                output = agent.run(payload)
                self.queue.complete(job["id"], output if isinstance(output, dict) else {"result": str(output)})
                return {"agent": agent.name, "task": job["kind"], "output": output}
            except EmergencyStop:
                self.queue.fail(job["id"], "parada de emergencia")
                raise
            except BudgetExceeded as e:
                self.queue.fail(job["id"], str(e))
                return {"agent": agent.name, "task": job["kind"], "error": str(e)}
            except Exception as e:
                self.queue.fail(job["id"], str(e))
                self.db.activity(agent.name, f"tarea {job['kind']} falló: {e}", "error")
                return {"agent": agent.name, "task": job["kind"], "error": str(e),
                        "trace": traceback.format_exc()[-400:]}

        if max_workers == 1 or len(jobs) == 1:
            for job in jobs:
                result["steps"].append(work(job))
        else:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                result["steps"].extend(pool.map(work, jobs))
        result["tasks_processed"] = result.get("tasks_processed", 0) + len(jobs)
        return True

    # ----------------------------------------------------- utilidades
    def _verify_sample(self, limit=3):
        """Verifica HEAD/GET la URL original de oportunidades recientes."""
        rows = self.db.query(
            "SELECT id, url FROM opportunities WHERE status IN ('new','scored','proposed') "
            "AND verified_at IS NULL ORDER BY found_at DESC LIMIT ?", (limit,))
        for row in rows:
            ok, info = search.verify_opportunity(row["url"], timeout=10)
            self.db.execute(
                "UPDATE opportunities SET verified_at=datetime('now'), "
                "status=CASE WHEN ? THEN status ELSE 'expired' END WHERE id=?",
                (1 if ok else 0, row["id"]))
            self.db.activity("SCOUT",
                             f"Verificación URL {'OK' if ok else 'CAÍDA'} ({info}): {row['url'][:80]}",
                             "info" if ok else "warn")


def cycle_once(verbose=True):
    engine = Engine()
    result = engine.run_cycle()
    if verbose:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return result
