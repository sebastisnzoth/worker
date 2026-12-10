import json
import threading
import urllib.request

import pytest

from worker.server import make_server
from worker.db import Database


@pytest.fixture()
def panel(tmp_path):
    server = make_server(port=0)
    # Base aislada: apuntar la DB a tmp para no tocar datos reales
    server.db = Database(path=str(tmp_path / "panel.db"))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    port = server.server_address[1]
    yield f"http://127.0.0.1:{port}", server
    server.shutdown()


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, json.loads(r.read().decode())


def _post(url, payload=None):
    data = json.dumps(payload or {}).encode()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status, json.loads(r.read().decode())


def test_state_endpoint(panel):
    base, _ = panel
    status, body = _get(base + "/api/state")
    assert status == 200
    for key in ("agents", "finance", "opportunities", "proposals",
                "authorizations", "activity", "deliverables", "emergency_stop"):
        assert key in body
    assert len(body["agents"]) == 14
    assert body["finance"]["goal_usd"] == 2000


def test_emergency_toggle_via_api(panel):
    base, server = panel
    _, stop = _post(base + "/api/emergency/stop")
    assert stop["emergency_stop"] is True
    _, state = _get(base + "/api/state")
    assert state["emergency_stop"] is True
    _, release = _post(base + "/api/emergency/release")
    assert release["emergency_stop"] is False


def test_earning_registered_but_unverified_by_default(panel):
    base, server = panel
    _post(base + "/api/earning", {"amount_usd": 25, "description": "test",
                                  "platform": "manual", "verified": False})
    row = server.db.query_one("SELECT amount_usd, verified FROM ledger WHERE kind='income'")
    assert row["amount_usd"] == 25.0
    assert row["verified"] == 0   # no se cuenta como dinero recibido sin verificación


def test_proposal_accept_creates_contract_and_client(panel):
    base, server = panel
    server.db.execute(
        "INSERT INTO opportunities(source, source_id, title, url, budget_usd, status) "
        "VALUES ('workana','x1','Prueba contrato','https://example.com', 150, 'proposed')")
    opp = server.db.query_one("SELECT id FROM opportunities WHERE source_id='x1'")
    server.db.execute(
        "INSERT INTO proposals(opportunity_id, lang, text, status) VALUES (?,?,?, 'sent')",
        (opp["id"], "es", "texto"))
    prop = server.db.query_one("SELECT id FROM proposals")
    _post(base + f"/api/proposal/{prop['id']}/accept")
    contract = server.db.query_one("SELECT * FROM contracts")
    client = server.db.query_one("SELECT * FROM clients")
    assert contract and contract["amount_usd"] == 150.0
    assert client is not None
