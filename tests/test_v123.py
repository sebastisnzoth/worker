"""v1.2.3 — Postulación real en plataformas: header oficial, bidder_id, sandbox,
evidencia externa obligatoria, funnel comercial honesto."""
import json

import pytest

from worker import bidding
from worker.db import Database
from worker.search import freelancer as fl


def cfg(live=True, sandbox=True, enabled=True, token="tok123", bid_enabled=True):
    return {
        "operation_mode": "supervised",
        "platforms": {"freelancer": {"enabled": enabled, "api_key": token, "sandbox": sandbox}},
        "bidding": {"enabled": bid_enabled, "live": live, "daily_cap": 5,
                    "min_budget_usd": 50, "min_score": 60,
                    "period_days": 7, "milestone_percentage": 50},
        "negotiation": {"auto_reply": False},
    }


def seed_opp(db, budget=300, source="freelancer"):
    db.execute(
        "INSERT INTO opportunities(source, url, title, category, budget_usd, score, status, requirements) "
        "VALUES (?,?,?,?,?,?, 'new', 'web dev')",
        (source, "https://www.freelancer.com/projects/123456", "Landing page", "web", budget, 80))
    return db.query_one("SELECT id FROM opportunities LIMIT 1")["id"]


class FakeResp:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


def test_validate_token_uses_official_header_and_sandbox(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "t1.db"))
    calls = []

    def fake_get(url, timeout=20, headers=None):
        calls.append((url, headers or {}))
        return 200, {"status": "success", "result": {"id": 777, "username": "sebastianzoth", "role": "employer"}}

    monkeypatch.setattr(fl, "http_get_json", fake_get)
    out = fl.validate_token(cfg(sandbox=True))
    assert out["ok"] is True and out["sandbox"] is True
    assert out["user"]["id"] == 777
    url, headers = calls[0]
    assert "freelancer-sandbox.com" in url
    assert headers.get("Freelancer-OAuth-V1") == "tok123"
    assert "Authorization" not in headers


def test_create_bid_sends_bidder_id_official_body(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "t2.db"))
    monkeypatch.setattr(fl, "http_get_json",
                        lambda url, timeout=20, headers=None: (200, {"status": "success",
                                                                    "result": {"id": 777, "username": "sz"}}))
    captured = {}

    def fake_urlopen(req, timeout=25):
        captured["url"] = req.full_url
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        captured["body"] = json.loads(req.data.decode())
        return FakeResp({"status": "success", "result": {"id": 9001, "bid_id": 9001}})

    monkeypatch.setattr(fl.urllib.request, "urlopen", fake_urlopen)
    out = fl.create_bid(cfg(sandbox=False), 123456, 250.0, description="Hola, puedo hacerlo")
    assert captured["body"]["bidder_id"] == 777
    assert captured["body"]["project_id"] == 123456
    assert captured["headers"]["freelancer-oauth-v1"] == "tok123"
    assert "www.freelancer.com" in captured["url"]


def test_place_bid_live_records_external_id(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "t3.db"))
    opp_id = seed_opp(db)
    monkeypatch.setattr(fl, "create_bid",
                        lambda config, project_id, amount, period_days=7, milestone_percentage=50, description="":
                        {"status": "success", "result": {"id": 4242}})
    out = bidding.place_bid(cfg(live=True, sandbox=True), db, opp_id, "Propuesta…", 300.0)
    assert out["ok"] and out["status"] == "sent" and out["external_id"] == "4242"
    row = db.query_one("SELECT status, external_id, bid_meta FROM proposals WHERE id=?",
                       (out["proposal_id"],))
    assert row["status"] == "sent" and row["external_id"] == "4242"
    assert json.loads(row["bid_meta"])["sandbox"] is True


def test_place_bid_ambiguous_failure_marks_uncertain_no_retry(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "t4.db"))
    opp_id = seed_opp(db)

    def boom(*a, **k):
        raise RuntimeError("timeout")

    monkeypatch.setattr(fl, "create_bid", boom)
    out = bidding.place_bid(cfg(live=True), db, opp_id, "Propuesta…", 300.0)
    assert out["ok"] is False and out["status"] == "uncertain"
    row = db.query_one("SELECT status, external_id FROM proposals WHERE id=?", (out["proposal_id"],))
    assert row["status"] == "uncertain" and not row["external_id"]


def test_place_bid_dry_run_sends_nothing(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "t5.db"))
    opp_id = seed_opp(db)
    out = bidding.place_bid(cfg(live=False), db, opp_id, "Propuesta…", 300.0)
    assert out["status"] == "dry_run"
    assert db.query_one("SELECT COUNT(*) c FROM proposals")["c"] == 0


def test_funnel_counts_only_verified_evidence(tmp_path):
    db = Database(path=str(tmp_path / "t6.db"))
    from worker import funnel
    opp_id = seed_opp(db)
    # postulación con evidencia externa
    db.execute("INSERT INTO proposals(opportunity_id, lang, text, status, external_id, sent_at) "
               "VALUES (?,'es','t','sent','bid-123', datetime('now'))", (opp_id,))
    # propuesta "enviada" a mano SIN evidencia → no cuenta
    db.execute("INSERT INTO proposals(opportunity_id, lang, text, status, sent_at) "
               "VALUES (?,'es','t','sent', datetime('now'))", (opp_id,))
    db.execute("INSERT INTO proposals(opportunity_id, lang, text, status) "
               "VALUES (?,'es','t','approved')", (opp_id,))
    db.execute("INSERT INTO outreach_log(to_ref, channel, status, detail) VALUES ('a@b.c','email','sent','campaña=hunter_outreach')")
    db.execute("INSERT INTO negotiations(lang, incoming, draft, decision, status, intent, client_email) "
               "VALUES ('es','hola','d','accept','pending_approval','accept','a@b.c')")
    db.execute("INSERT INTO ledger(kind, amount_usd, description, verified, sandbox, platform, external_id) "
               "VALUES ('income',190,'anticipo',1,0,'paypal','cap-1')")
    db.execute("INSERT INTO ledger(kind, amount_usd, description, verified, sandbox, platform, external_id) "
               "VALUES ('income',50,'prueba sandbox',1,1,'paypal','cap-2')")
    counts = funnel.counts(db)
    assert counts["projects_found"] == 1
    assert counts["bids_sent"] == 1          # solo la que tiene external_id
    assert counts["approved_unsent"] == 1
    assert counts["clients_contacted"] == 1
    assert counts["replies_received"] == 1 and counts["acceptances"] == 1
    assert counts["collected_real_usd"] == 190.0 and counts["collected_real_count"] == 1
    assert counts["collected_sandbox_usd"] == 50.0 and counts["collected_sandbox_count"] == 1
    ev = funnel.evidence(db)
    assert ev[0]["external_id"] == "bid-123"


def test_funnel_blockers_reported(tmp_path):
    db = Database(path=str(tmp_path / "t7.db"))
    from worker import funnel
    blocked = funnel.blockers(cfg(enabled=False, token="", bid_enabled=False), db)
    channels = {b["channel"] for b in blocked}
    assert "freelancer" in channels and "email" in channels
    ready_cfg = cfg(enabled=True, token="tok", bid_enabled=True, live=True, sandbox=False)
    # con live+producción y todo habilitado, no debe quedar blocker de freelancer
    blocked2 = funnel.blockers(ready_cfg, db)
    assert all(b["channel"] != "freelancer" for b in blocked2)
