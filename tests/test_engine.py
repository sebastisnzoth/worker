import json
import time

import pytest

from worker import engine as engine_mod
from worker.db import Database
from worker.engine import Engine
from worker.security import Guard, EmergencyStop


def _cfg(tmp_path):
    return {
        "system_name": "WORKER",
        "monthly_goal_usd": 2000,
        "budget_max_usd": 0.0,
        "llm_calls_per_hour": 20,
        "max_tasks_per_cycle": 5,
        "cycle_sleep_seconds": 1,
        "languages": ["es", "pt", "en"],
        "skills": ["redacción", "excel"],
        "min_budget_usd": 50,
        "auto_send_proposals": False,
        "freellmapi": {"base_url": "http://127.0.0.1:9/v1", "api_key": "",
                       "timeout_seconds": 1, "max_consumption_per_cycle": 2},
        "payments": {"currency_accounts": ["USD", "BRL", "ARS"], "providers_enabled": [],
                     "mercadopago": {"enabled": False}, "stripe": {"enabled": False},
                     "paypal": {"enabled": False}},
        "platforms": {"remoteok": {"enabled": False}, "remotive": {"enabled": False},
                      "arbeitnow": {"enabled": False}, "weworkremotely": {"enabled": False},
                      "workana": {"enabled": True}, "upwork": {"enabled": False},
                      "freelancer": {"enabled": False}},
    }


def test_cycle_end_to_end_with_fixture_opportunities(tmp_path, monkeypatch, sample_opp):
    db = Database(path=str(tmp_path / "engine.db"))

    fixture = [dict(sample_opp) for _ in range(3)]
    for i, o in enumerate(fixture):
        o["source_id"] = f"fixture-{i}"
        o["url"] = f"https://example.com/job/{i}"
        o["title"] = f"Redacción de artículos SEO para blog #{i}"  # títulos distintos

    monkeypatch.setattr(engine_mod.search, "run_search",
                        lambda cfg: (fixture, [], ["fixture"]))
    monkeypatch.setattr(engine_mod.Engine, "_verify_sample", lambda self, limit=3: None)

    eng = Engine(config=_cfg(tmp_path), db=db)
    result = eng.run_cycle()

    # SCOUT insertó, ANALYST puntuó, SALES redactó propuestas pendientes de aprobación
    opps = db.query("SELECT status, score FROM opportunities")
    assert len(opps) == 3
    assert all(o["status"] == "proposed" for o in opps)
    proposals = db.query("SELECT status FROM proposals")
    assert len(proposals) == 3
    assert all(p["status"] == "pending_approval" for p in proposals)  # nada se envía solo

    # FINANCE reportó progreso
    assert result["finance"]["goal_usd"] == 2000
    assert result["finance"]["income_usd"] == 0.0


def test_emergency_stop_blocks_cycle(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "stop.db"))
    monkeypatch.setattr("worker.security.EMERGENCY_FILE", str(tmp_path / "EMERGENCY_STOP"))
    monkeypatch.setattr("worker.engine.EMERGENCY_FILE", str(tmp_path / "EMERGENCY_STOP"),
                        raising=False)
    with open(str(tmp_path / "EMERGENCY_STOP"), "w") as f:
        f.write("test stop")
    eng = Engine(config=_cfg(tmp_path), db=db)
    with pytest.raises(EmergencyStop):
        eng.run_cycle()


def test_budget_zero_blocks_any_spend(tmp_path):
    db = Database(path=str(tmp_path / "b.db"))
    guard = Guard({"budget_max_usd": 0.0}, db)
    with pytest.raises(Exception):
        guard.authorize_spend(0.01, "prueba")


def test_forbidden_operations_blocked(tmp_path):
    db = Database(path=str(tmp_path / "f.db"))
    guard = Guard({"budget_max_usd": 0.0}, db)
    for op in ("withdraw_funds", "transfer_funds", "payout"):
        with pytest.raises(Exception):
            guard.check_operation(op)


def test_scout_marks_same_title_across_sources_as_duplicate(tmp_path, monkeypatch, sample_opp):
    db = Database(path=str(tmp_path / "dedup.db"))
    a = dict(sample_opp, source="remotive", source_id="aa", url="https://a.com/1",
             title="Redactor SEO para e-commerce")
    b = dict(sample_opp, source="remoteok", source_id="bb", url="https://b.com/2",
             title="Redactor SEO para e-commerce")
    monkeypatch.setattr(engine_mod.search, "run_search",
                        lambda cfg: ([a, b], [], ["remotive", "remoteok"]))
    monkeypatch.setattr(engine_mod.Engine, "_verify_sample", lambda self, limit=3: None)
    eng = Engine(config=_cfg(tmp_path), db=db)
    eng.agents["SCOUT"].run()
    rows = db.query("SELECT status, COUNT(*) c FROM opportunities GROUP BY status")
    by_status = {r["status"]: r["c"] for r in rows}
    assert by_status.get("duplicate", 0) == 1
    assert by_status.get("new", 0) == 1


def test_deliverable_and_qa(tmp_path, monkeypatch):
    from worker import deliverables
    monkeypatch.setattr(deliverables, "DELIVERABLES_DIR", str(tmp_path))
    path = deliverables.article("Prueba WORKER", lang="es", words=200)
    passed, results = deliverables.qa_review(path)
    assert passed is True
