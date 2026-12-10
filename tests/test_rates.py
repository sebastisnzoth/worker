import json
import time

from worker import rates


def test_convert_usd_with_known_rates():
    r = {"BRL": 5.0, "ARS": 1200.0, "date": "2026-12-10",
         "source": "test", "verified": True}
    out = rates.convert_usd(100, r)
    assert out["BRL"] == 500.0 and out["ARS"] == 120000.0 and out["USD"] == 100.0
    assert out["rates_verified"] is True


def test_fallback_when_no_network_and_no_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(rates, "CACHE_FILE", str(tmp_path / "cache.json"))

    class Boom:
        def __init__(self, *a, **k): pass
        def __enter__(self): raise OSError("sin red")
        def __exit__(self, *a): return False

    monkeypatch.setattr(rates.urllib.request, "urlopen", lambda *a, **k: Boom())
    out = rates.get_rates(force_refresh=True, timeout=1)
    assert out["verified"] is False
    assert "NO VERIFICADO" in out["source"]


def test_fresh_cache_is_used(tmp_path, monkeypatch):
    cache_file = tmp_path / "cache.json"
    cache_file.write_text(json.dumps({
        "BRL": 5.3, "ARS": 1100.0, "date": "2026-12-09",
        "source": "cache-test", "verified": True,
        "fetched_at_epoch": time.time()}))
    monkeypatch.setattr(rates, "CACHE_FILE", str(cache_file))
    out = rates.get_rates()
    assert out["BRL"] == 5.3 and out["from_cache"] is True
