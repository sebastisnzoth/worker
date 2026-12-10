import hashlib
import hmac
import json
import time

from worker import payments
from worker.db import Database


def _stripe_sig(payload: bytes, secret: str, ts: int):
    signed = f"{ts}.".encode() + payload
    return hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()


def test_stripe_webhook_valid():
    secret = "whsec_test"
    payload = json.dumps({"id": "evt_1", "type": "checkout.session.completed",
                          "data": {"object": {"amount_total": 15000, "id": "cs_1"}}}).encode()
    ts = int(time.time())
    header = f"t={ts},v1={_stripe_sig(payload, secret, ts)}"
    assert payments.stripe_verify_webhook(payload, header, secret) is True


def test_stripe_webhook_rejects_bad_signature_and_old_timestamp():
    secret = "whsec_test"
    payload = b'{"id":"evt_2"}'
    ts = int(time.time())
    assert payments.stripe_verify_webhook(payload, f"t={ts},v1=deadbeef", secret) is False
    old = ts - 10000
    header = f"t={old},v1={_stripe_sig(payload, secret, old)}"
    assert payments.stripe_verify_webhook(payload, header, secret) is False


def test_mercadopago_webhook_valid():
    secret = "mp_secret"
    ts = "1700000000"
    manifest = f"id:12345;request-id:req-abc;ts:{ts};"
    v1 = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    assert payments.mercadopago_verify_webhook(
        {"data.id": "12345"}, f"ts={ts},v1={v1}", "req-abc", secret) is True
    assert payments.mercadopago_verify_webhook(
        {"data.id": "99999"}, f"ts={ts},v1={v1}", "req-abc", secret) is False


def test_income_not_duplicated(tmp_path):
    db = Database(path=str(tmp_path / "pay.db"))
    r1 = payments.record_income(db, "stripe", "evt_dup_1", 100.0, fee_usd=3.0,
                                platform="stripe", description="test")
    r2 = payments.record_income(db, "stripe", "evt_dup_1", 100.0, fee_usd=3.0,
                                platform="stripe", description="test")
    assert r1["recorded"] is True and r2["recorded"] is False
    row = db.query_one("SELECT COALESCE(SUM(amount_usd),0) s, COUNT(*) n FROM ledger WHERE kind='income'")
    assert row["s"] == 100.0 and row["n"] == 1
    fee = db.query_one("SELECT COUNT(*) n FROM ledger WHERE kind='fee'")
    assert fee["n"] == 1


def test_webhook_event_idempotency(tmp_path):
    db = Database(path=str(tmp_path / "wh.db"))
    first = payments.record_webhook_event(db, "stripe", "evt_x", "type", {"a": 1})
    second = payments.record_webhook_event(db, "stripe", "evt_x", "type", {"a": 1})
    assert first is True and second is False


def test_providers_disabled_by_default(tmp_path):
    cfg = {"payments": {"stripe": {"enabled": False}, "mercadopago": {"enabled": False},
                        "paypal": {"enabled": False}}}
    for name in ("stripe", "mercadopago", "paypal"):
        assert payments.provider_enabled(cfg, name) is False
