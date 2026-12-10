"""Verificación del sistema WORKER con un FreeLLMAPI simulado local.

Esto prueba la LÓGICA de conexión (auth, detección de modelos, selección
gratuita, 401, límites). NO reemplaza la prueba contra un FreeLLMAPI real:
exo está documentado en docs/LIMITACIONES.md.
"""
import json
import threading
import pytest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from worker.llm import FreeLLMClient, LLMAuthError, LLMError
from worker.db import Database
from worker.security import Guard


class MockHandler(BaseHTTPRequestHandler):
    mode = "ok"          # ok | auth_error
    models = [
        {"id": "gpt-4o-pro"},
        {"id": "llama-3.3-70b-free"},
        {"id": "qwen2.5-72b:free"},
    ]

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/models":
            if self.mode == "auth_error":
                return self._send(401, {"error": {"message": "invalid api key"}})
            return self._send(200, {"data": self.models})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/v1/chat/completions":
            if self.mode == "auth_error":
                return self._send(401, {"error": {"message": "invalid api key"}})
            length = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(length) or b"{}")
            assert req["model"] not in ("gpt-4o-pro",), "WORKER jamás debe elegir un modelo pago"
            return self._send(200, {
                "choices": [{"message": {"role": "assistant",
                                         "content": "Propuesta de prueba REAL via IA simulada."}}],
                "usage": {"prompt_tokens": 50, "completion_tokens": 20},
            })
        return self._send(404, {"error": "not found"})


@pytest.fixture()
def mock_llm(tmp_path):
    MockHandler.mode = "ok"
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    cfg = {"freellmapi": {"base_url": f"http://127.0.0.1:{server.server_port}/v1",
                          "api_key": "test-key-local",
                          "max_consumption_per_cycle": 2}}
    db = Database(path=str(tmp_path / "t.db"))
    guard = Guard({"budget_max_usd": 0.0, "llm_calls_per_hour": 100}, db)
    yield cfg, db, guard, server
    server.shutdown()


def test_diagnose_ok_and_free_model_selection(mock_llm):
    cfg, db, guard, _ = mock_llm
    client = FreeLLMClient(cfg, db=db, guard=guard)
    report = client.diagnose()
    assert report["reachable"] is True
    assert report["authenticated"] is True
    assert len(report["models"]) == 3
    assert set(report["free_models"]) == {"llama-3.3-70b-free", "qwen2.5-72b:free"}
    assert report["selected_model"] in ("llama-3.3-70b-free", "qwen2.5-72b:free")


def test_chat_uses_free_model_and_records_usage(mock_llm):
    cfg, db, guard, _ = mock_llm
    client = FreeLLMClient(cfg, db=db, guard=guard)
    out = client.chat([{"role": "user", "content": "Hola"}])
    assert "IA simulada" in out["content"]
    row = db.query_one("SELECT COUNT(*) c FROM llm_usage")
    assert row["c"] == 1


def test_consumption_limit_per_cycle(mock_llm):
    cfg, db, guard, _ = mock_llm
    client = FreeLLMClient(cfg, db=db, guard=guard)
    client.begin_cycle()
    client.chat([{"role": "user", "content": "1"}])
    client.chat([{"role": "user", "content": "2"}])
    with pytest.raises(LLMError):
        client.chat([{"role": "user", "content": "3"}])  # supera max_consumption_per_cycle=2


def test_auth_error_diagnosis(mock_llm, tmp_path):
    cfg, db, guard, server = mock_llm
    MockHandler.mode = "auth_error"
    client = FreeLLMClient(cfg, db=db, guard=guard)
    report = client.diagnose()
    assert report["reachable"] is False
    assert any("401" in e for e in report["errors"])
    assert "config.local.json" in report["hint"]
    with pytest.raises(LLMAuthError):
        client.chat([{"role": "user", "content": "hola"}])
