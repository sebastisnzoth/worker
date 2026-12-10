from worker import memory, queue as qmod
from worker.db import Database
from worker.memory import Memory
from worker.queue import JobQueue


def test_memory_roundtrip(db):
    m = Memory(db)
    m.remember("test", "clave", {"a": [1, 2, 3], "b": "texto"})
    assert m.recall("test", "clave") == {"a": [1, 2, 3], "b": "texto"}
    m.remember("test", "clave", "valor-actualizado")
    assert m.recall("test", "clave") == "valor-actualizado"
    assert m.recall("test", "inexistente", "default") == "default"


def test_queue_priority_and_completion(db):
    q = JobQueue(db)
    q.enqueue("SCOUT", "low", {}, priority=9)
    q.enqueue("CEO", "high", {}, priority=1)
    job = q.dequeue()
    assert job["kind"] == "high"
    q.complete(job["id"], {"ok": True})
    job2 = q.dequeue()
    assert job2["kind"] == "low"
    row = db.query_one("SELECT status FROM jobs WHERE kind='high'")
    assert row["status"] == "done"


def test_queue_retry_then_failed(db):
    q = JobQueue(db)
    job_id = q.enqueue("BUILDER", "boom", {}, priority=5)
    for _ in range(3):
        job = q.dequeue()
        if job is None:
            break
        q.fail(job["id"], "error de prueba", max_attempts=3)
    row = db.query_one("SELECT status, attempts FROM jobs WHERE id=?", (job_id,))
    assert row["status"] == "failed"


def test_db_activity(db):
    db.activity("TEST", "mensaje de prueba", "info")
    row = db.query_one("SELECT agent, message FROM activity WHERE agent='TEST'")
    assert row["message"] == "mensaje de prueba"
