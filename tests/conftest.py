import json
import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from worker.db import Database


@pytest.fixture()
def db(tmp_path):
    return Database(path=str(tmp_path / "runtime.db"))


@pytest.fixture()
def sample_opp():
    return {
        "source": "freelancer",
        "source_id": "abc123",
        "title": "Redacción de 5 artículos SEO para blog",
        "url": "https://www.freelancer.com/projects/ejemplo",
        "category": "redacción",
        "budget_usd": 180.0,
        "budget_raw": "USD 180",
        "currency": "USD",
        "client_name": "Cliente Ejemplo",
        "requirements": "Blog de e-commerce, 800 palabras cada uno, ES.",
        "published_at": "2026-12-09",
        "is_freelance": 1,
        "evidence": "https://www.freelancer.com/projects/ejemplo",
    }
