"""Cola de trabajos compartida entre agentes (SQLite, prioridad FIFO).

Los agentes encolan tareas; el motor las despacha al especialista correcto.
Reintentos con límite de intentos y registro de error.
"""
import json


class JobQueue:
    def __init__(self, db):
        self.db = db

    def enqueue(self, agent, kind, payload, priority=5):
        cur = self.db.execute(
            "INSERT INTO jobs(agent, kind, payload, priority) VALUES (?,?,?,?)",
            (agent, kind, json.dumps(payload, ensure_ascii=False), int(priority)),
        )
        return cur.lastrowid

    def dequeue(self, agents=None):
        """Toma la próxima tarea pending (mayor prioridad, más vieja primero)."""
        if agents:
            marks = ",".join("?" * len(agents))
            sql = (f"SELECT * FROM jobs WHERE status='pending' AND agent IN ({marks}) "
                   "ORDER BY priority ASC, id ASC LIMIT 1")
            params = tuple(agents)
        else:
            sql = ("SELECT * FROM jobs WHERE status='pending' "
                   "ORDER BY priority ASC, id ASC LIMIT 1")
            params = ()
        rows = self.db.query(sql, params)
        if not rows:
            return None
        job = rows[0]
        self.db.execute(
            "UPDATE jobs SET status='running', started_at=datetime('now'), "
            "attempts=attempts+1 WHERE id=? AND status='pending'",
            (job["id"],),
        )
        # Verificar que la tomamos realmente (evita doble consumo)
        fresh = self.db.query_one("SELECT * FROM jobs WHERE id=?", (job["id"],))
        if not fresh or fresh["status"] != "running":
            return None
        fresh["payload"] = json.loads(fresh["payload"])
        return fresh

    def complete(self, job_id, result=None):
        self.db.execute(
            "UPDATE jobs SET status='done', result=?, finished_at=datetime('now') WHERE id=?",
            (json.dumps(result, ensure_ascii=False) if result is not None else None, job_id),
        )

    def fail(self, job_id, error, max_attempts=3):
        job = self.db.query_one("SELECT attempts FROM jobs WHERE id=?", (job_id,))
        attempts = job["attempts"] if job else max_attempts
        status = "pending" if attempts < max_attempts else "failed"
        self.db.execute(
            "UPDATE jobs SET status=?, error=?, finished_at=CASE WHEN ?='failed' "
            "THEN datetime('now') ELSE NULL END WHERE id=?",
            (status, str(error), status, job_id),
        )

    def cancel_all(self):
        self.db.execute("UPDATE jobs SET status='cancelled' WHERE status IN ('pending','running')")

    def pending_count(self):
        return self.db.query_one("SELECT COUNT(*) c FROM jobs WHERE status='pending'")["c"]

    def recent(self, limit=20):
        rows = self.db.query(
            "SELECT id,agent,kind,status,priority,attempts,error,created_at,finished_at "
            "FROM jobs ORDER BY id DESC LIMIT ?", (limit,))
        return rows
