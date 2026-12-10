"""v1.2.1 — PayPal como proveedor principal (captura + sondeo), seguimientos, ACTIVAR.

Ninguna prueba toca redes externas ni cobra de verdad (HTTP mockeado).
"""
import json

import pytest

from worker import payments, payment_poller, followup, selection, activate
from worker.db import Database
from worker.orders import create_order, create_deposit_request


def cfg(**over):
    base = {
        "min_budget_usd": 50, "max_contract_usd": 5000, "operation_mode": "supervised",
        "selection": {"ai_verify": True},
        "payments": {"mercadopago": {"enabled": False, "sandbox": True, "access_token": ""},
                     "stripe": {"enabled": False, "sandbox": True, "secret_key": ""},
                     "paypal": {"enabled": True, "sandbox": True,
                                "client_id": "cid", "client_secret": "csec"}},
        "negotiation": {"auto_reply": False},
        "email": {"enabled": False, "daily_cap": 10, "auto_send": False},
        "freellmapi": {"base_url": "http://127.0.0.1:9/v1", "api_key": "",
                       "timeout_seconds": 1, "max_consumption_per_cycle": 2},
        "platforms": {"freelancer": {"enabled": False}},
    }
    base.update(over)
    return base


def _mock_paypal_token(monkeypatch):
    monkeypatch.setattr(payments, "_paypal_token", lambda cfg_: "fake-token")


def _mock_order_response():
    return {"id": "7RD75161J8529160S", "status": "CREATED",
            "links": [{"rel": "approve", "href": "https://www.sandbox.paypal.com/checkoutnow?token=7RD75161J8529160S"},
                      {"rel": "self", "href": "https://api-m.sandbox.paypal.com/v2/checkout/orders/7RD75161J8529160S"}],
            "purchase_units": [{"reference_id": "W-TEST-deposit",
                                "amount": {"currency_code": "USD", "value": "95.00"}}]}


def test_paypal_deposit_request_persists_ref_and_url(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "o.db"))
    c = cfg()

    def fake_http(url, method="GET", headers=None, body=None, timeout=25):
        if url.endswith("/v2/checkout/orders") and method == "POST":
            return 201, _mock_order_response()
        return 404, {}

    monkeypatch.setattr(payments, "_http_json", fake_http)
    _mock_paypal_token(monkeypatch)
    order = create_order(db, "product_descriptions_30", "Cliente Prueba", "cli@example.com")
    out = create_deposit_request(c, db, db.query_one("SELECT * FROM orders WHERE id=?", (order["id"],)))
    assert out["provider"] == "paypal"
    assert out["reference"] == "7RD75161J8529160S"
    assert "checkoutnow" in (out.get("url") or "")
    saved = db.query_one("SELECT deposit_ref FROM orders WHERE id=?", (order["id"],))
    assert saved["deposit_ref"] == "7RD75161J8529160S"


def test_paypal_poller_captures_approved_order(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "p.db"))
    c = cfg()
    order = create_order(db, "product_descriptions_30", "Cliente Prueba", "cli@example.com")
    db.execute("UPDATE orders SET deposit_ref=? WHERE id=?", ("7RD75161J8529160S", order["id"]))

    calls = {"capture": 0}

    def fake_http(url, method="GET", headers=None, body=None, timeout=25):
        if url.endswith("/v2/checkout/orders/7RD75161J8529160S") and method == "GET":
            return 200, {"id": "7RD75161J8529160S", "status": "APPROVED",
                         "purchase_units": [{"reference_id": "x", "custom_id": "W-TEST:deposit",
                                             "amount": {"currency_code": "USD",
                                                        "value": "95.00"}}]}
        if url.endswith("/v2/checkout/orders/7RD75161J8529160S/capture") and method == "POST":
            calls["capture"] += 1
            return 201, {"id": "7RD75161J8529160S", "status": "COMPLETED",
                         "purchase_units": [{"payments": {"captures": [
                             {"id": "CAPTURE123", "status": "COMPLETED",
                              "amount": {"currency_code": "USD", "value": "95.00"},
                              "seller_receivable_breakdown": {
                                  "paypal_fee": {"currency_code": "USD", "value": "3.10"},
                                  "net_amount": {"currency_code": "USD", "value": "91.90"}}}]}}]}
        return 404, {}

    monkeypatch.setattr(payments, "_http_json", fake_http)
    _mock_paypal_token(monkeypatch)
    out = payment_poller.poll_once(c, db)
    assert calls["capture"] == 1
    ledger = db.query_one("SELECT * FROM ledger WHERE external_id='poll-paypal-CAPTURE123'")
    assert ledger is not None
    assert float(ledger["amount_usd"]) == pytest.approx(95.00, abs=0.01)
    assert int(ledger["sandbox"]) == 1
    updated = db.query_one("SELECT status FROM orders WHERE id=?", (order["id"],))
    assert updated["status"] == "in_production"
    # Idempotente: segunda pasada no duplica el ledger
    payment_poller.poll_once(c, db)
    n = db.query_one("SELECT COUNT(*) c FROM ledger WHERE external_id='poll-paypal-CAPTURE123'")["c"]
    assert n == 1


def test_paypal_live_blocked_until_owner_approves(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "l.db"))
    c = cfg(payments={"paypal": {"enabled": True, "sandbox": False,
                                 "client_id": "cid", "client_secret": "csec",
                                 "production_approved": False}})
    _mock_paypal_token(monkeypatch)
    with pytest.raises(payments.PermissionDenied):
        payments.paypal_create_order(c, 10.0, "test")
    c2 = cfg(payments={"paypal": {"enabled": True, "sandbox": False,
                                  "client_id": "cid", "client_secret": "csec",
                                  "production_approved": True}})
    monkeypatch.setattr(payments, "_http_json",
                        lambda *a, **k: (201, _mock_order_response()))
    order = payments.paypal_create_order(c2, 10.0, "test")
    assert order["id"] == "7RD75161J8529160S"


def test_followup_dry_run_does_not_consume_attempts(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "f.db"))
    c = cfg()  # email deshabilitado → send_email devuelve dry_run
    followup.schedule_followup(db, "cli@example.com", "manual", "Hola", "Cuerpo")
    db.execute("UPDATE followups SET next_at=datetime('now','-1 hour')")
    items = followup.due_followups(db, limit=5)
    assert len(items) == 1
    out = followup.process_due(c, db, limit=5)
    assert out["results"][0]["status"] == "deferred_dry_run"
    item = db.query_one("SELECT * FROM followups WHERE email='cli@example.com'")
    assert int(item["attempts"]) == 0
    assert item["status"] == "pending"


def test_followup_sent_then_replied_stops_cadence(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "f2.db"))
    c = cfg()
    from worker import emailer
    sent = []
    monkeypatch.setattr(emailer, "send_email",
                        lambda *a, **k: sent.append(k) or {"ok": True, "status": "sent"})
    followup.schedule_followup(db, "cli@example.com", "manual", "Hola", "Cuerpo")
    db.execute("UPDATE followups SET next_at=datetime('now','-1 hour')")
    out = followup.process_due(c, db, limit=5)
    assert out["results"][0]["status"] == "sent"
    followup.mark_replied(db, "cli@example.com")
    remaining = followup.due_followups(db, limit=5)
    assert remaining == []
    item = db.query_one("SELECT status FROM followups WHERE email='cli@example.com'")
    assert item["status"] == "replied"


def test_followup_no_duplicates_and_max_attempts(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "f3.db"))
    followup.schedule_followup(db, "cli@example.com", "manual", "A", "B")
    followup.schedule_followup(db, "cli@example.com", "manual", "A", "B")  # duplicado
    row = db.query_one("SELECT COUNT(*) c FROM followups")
    assert row["c"] == 1
    # 2 envíos → done
    from worker import emailer
    monkeypatch.setattr(emailer, "send_email", lambda *a, **k: {"ok": True, "status": "sent"})
    for _ in range(2):
        db.execute("UPDATE followups SET next_at=datetime('now','-1 hour'), attempts=attempts")
        followup.process_due(cfg(), db, limit=5)
    item = db.query_one("SELECT status, attempts FROM followups")
    assert int(item["attempts"]) == 2
    assert item["status"] == "done"


def test_ai_selection_can_veto(tmp_path):
    db = Database(path=str(tmp_path / "ai.db"))
    c = cfg()
    db.execute(
        "INSERT INTO opportunities(source, title, url, is_freelance, budget_usd, status, type) "
        "VALUES ('test','Proyecto X','https://example.com/1',1,100,'new','freelance_project')")

    class FakeLLM:
        def available(self):
            return True

        def chat(self, messages, max_tokens=40, temperature=0.0):
            return {"content": "NO - requiere presencia permanente en oficina"}

    res = selection.ai_filter_new(db, c, FakeLLM())
    assert res["vetoed"] == 1
    row = db.query_one("SELECT status, filtered_reason FROM opportunities LIMIT 1")
    assert row["status"] == "filtered"
    assert "ia:" in row["filtered_reason"]


def test_activate_blocked_without_payment_provider(tmp_path):
    db = Database(path=str(tmp_path / "a.db"))
    c = cfg(payments={"paypal": {"enabled": False, "sandbox": True},
                      "stripe": {"enabled": False, "sandbox": True},
                      "mercadopago": {"enabled": False, "sandbox": True}})
    out = activate.readiness(c, db)
    assert out["ready"] is False
    assert any("proveedor de cobro" in b for b in out["blockers"])


def test_activate_ready_with_paypal_sandbox(tmp_path):
    db = Database(path=str(tmp_path / "a2.db"))
    c = cfg()
    out = activate.readiness(c, db)
    assert out["ready"] is True
    assert out["blockers"] == []
    assert any("SANDBOX" in n for n in out["notes"])
