from worker.search.base import (
    parse_budget_usd, strip_html, stable_id, make_opportunity)


def test_parse_budget_usd_variants():
    assert parse_budget_usd("Budget: USD 1,500 fixed") == 1500.0
    assert parse_budget_usd("$250 por este trabajo") == 250.0
    assert parse_budget_usd("R$ 1.000,00") == 190.0   # ≈ referencia 0.19
    assert parse_budget_usd("1000 USD") == 1000.0
    assert parse_budget_usd("sin presupuesto declarado") is None


def test_strip_html():
    assert strip_html("<p>Hola <b>mundo</b></p>") == "Hola mundo"
    assert strip_html("a &amp; b") == "a & b"
    assert strip_html(None) == ""


def test_stable_id_deterministic():
    assert stable_id("http://x.com/a", "t") == stable_id("http://x.com/a", "t")
    assert stable_id("http://x.com/a", "t") != stable_id("http://x.com/b", "t")


def test_make_opportunity_builds_evidence(sample_opp):
    o = make_opportunity("remotive", "https://example.com/job/1",
                         "Redactor<span>SEO</span>", budget_usd=100,
                         requirements="<p>Texto</p>")
    assert o["source"] == "remotive"
    assert o["title"] == "Redactor SEO"
    assert o["evidence"] == "https://example.com/job/1"
    assert o["requirements"] == "Texto"
    assert o["source_id"]


def test_dedupes_in_scout_via_insert_or_ignore(db, sample_opp):
    sql = ("INSERT OR IGNORE INTO opportunities (source, source_id, title, url) "
           "VALUES (?,?,?,?)")
    db.execute(sql, (sample_opp["source"], sample_opp["source_id"], sample_opp["title"], sample_opp["url"]))
    db.execute(sql, (sample_opp["source"], sample_opp["source_id"], sample_opp["title"], sample_opp["url"]))
    row = db.query_one("SELECT COUNT(*) c FROM opportunities")
    assert row["c"] == 1
