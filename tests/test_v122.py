"""v1.2.2 — Canal WORKERIA: etiquetado IMAP, Message-ID, scoping estricto, captación 1:1.

Nada toca redes externas: SMTP/IMAP mockeados. Tu correo personal nunca se abre.
"""
import json

from worker import emailer, proposals, leads_outreach
from worker.db import Database


def cfg(**over):
    base = {
        "operation_mode": "supervised",
        "min_budget_usd": 50, "max_contract_usd": 5000,
        "selection": {"ai_verify": True},
        "payments": {"paypal": {"enabled": False, "sandbox": True},
                     "stripe": {"enabled": False, "sandbox": True},
                     "mercadopago": {"enabled": False, "sandbox": True}},
        "platforms": {"freelancer": {"enabled": False}},
        "negotiation": {"auto_reply": False},
        "email": {"enabled": True, "smtp_host": "smtp.gmail.com", "smtp_port": 465,
                  "smtp_user": "sebastianzoth@gmail.com", "smtp_password": "app-pass",
                  "imap_host": "imap.gmail.com", "imap_port": 993,
                  "from_name": "Sebastián — WORKERIA", "daily_cap": 10,
                  "auto_send": True, "label": "WORKERIA", "scan_label": "WORKERIA"},
        "freellmapi": {"base_url": "http://127.0.0.1:9/v1", "api_key": "",
                       "timeout_seconds": 1},
    }
    base.update(over)
    return base


class FakeSMTP:
    instances = []

    def __init__(self, host, port, context=None, timeout=30):
        self.host = host
        self.sent = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, pw):
        self.user = user

    def send_message(self, msg):
        self.sent.append(msg)


class FakeIMAP:
    instances = []
    label_exists = True
    selected = []
    appended = []

    def __init__(self, host, port, timeout=30):
        self.host = host
        selected, appended = FakeIMAP.selected, FakeIMAP.appended
        del selected[:]
        del appended[:]
        FakeIMAP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, pw):
        self.user = user

    def create(self, mailbox):
        FakeIMAP.label_exists = True
        return ("OK", [b"created"])

    def list(self, ref, pattern):
        if FakeIMAP.label_exists:
            return ("OK", [b'(\\HasNoChildren) "/" "WORKERIA"'])
        return ("OK", [None])

    def select(self, mailbox):
        FakeIMAP.selected.append(mailbox)
        return ("OK", [b"1"])

    def search(self, charset, criteria):
        return ("OK", [b""])

    def fetch(self, num, spec):
        return ("OK", [(b"1", b"From: x <n@x.com>\nSubject: hola\n\nbaja")])

    def append(self, mailbox, flags, date, message):
        FakeIMAP.appended.append((mailbox, message))
        return ("OK", [b"appended"])


def _patch(monkeypatch):
    monkeypatch.setattr(emailer.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setattr(emailer.imaplib, "IMAP4_SSL", FakeIMAP)
    FakeSMTP.instances.clear()
    FakeIMAP.instances.clear()
    FakeIMAP.label_exists = True


def test_send_email_real_path_message_id_label_and_log(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "e.db"))
    _patch(monkeypatch)
    out = emailer.send_email(cfg(), db, "lead@example.com", "Propuesta SEO", "Hola, te propongo…",
                             lang="es", campaign="proposal:1", allow_real_send=True)
    assert out["status"] == "sent"
    assert out["message_id"].startswith("<wkr-")
    row = db.query_one("SELECT * FROM outreach_log WHERE to_ref='lead@example.com'")
    assert row["message_id"] == out["message_id"]
    assert FakeIMAP.appended and FakeIMAP.appended[0][0] == '"WORKERIA"'
    fu = db.query_one("SELECT status FROM followups WHERE email='lead@example.com'")
    assert fu is not None  # seguimiento programado


def test_check_replies_never_opens_inbox(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "e2.db"))
    _patch(monkeypatch)
    out = emailer.check_replies(cfg(), db)
    assert out["ok"] is True
    assert FakeIMAP.selected == ['"WORKERIA"']
    assert "INBOX" not in FakeIMAP.selected


def test_check_replies_creates_label_when_missing_without_touching_inbox(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "e3.db"))
    _patch(monkeypatch)
    FakeIMAP.label_exists = False
    out = emailer.check_replies(cfg(), db)
    assert out["ok"] is True
    assert out["replies"] == 0
    assert "WORKERIA" in out["detail"]
    assert FakeIMAP.selected == []  # nunca seleccionó INBOX


def test_leads_outreach_sends_to_osm_email_and_marks_contacted(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "e4.db"))
    _patch(monkeypatch)
    db.execute(
        "INSERT INTO leads(source, ref, name, category, email, digital_need, status) "
        "VALUES ('osm','osm/node/1','Padaria Central','bakery','padaria@example.com','sin_sitio_web','new')")
    db.execute(
        "INSERT INTO leads(source, ref, name, category, email, digital_need, status) "
        "VALUES ('osm','osm/node/2','Sin Email','cafe',NULL,'sin_sitio_web','new')")
    out = leads_outreach.process_new_leads(cfg(), db, limit=5)
    assert out["sent"] == 1 and out["checked"] == 1
    lead = db.query_one("SELECT status FROM leads WHERE ref='osm/node/1'")
    assert lead["status"] == "contacted"
    # Segunda pasada: no duplica contacto (ventana 30 días)
    out2 = leads_outreach.process_new_leads(cfg(), db, limit=5)
    assert out2["sent"] == 0 and out2["checked"] == 0


def test_leads_outreach_dry_run_when_email_disabled(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "e5.db"))
    _patch(monkeypatch)
    c_off = cfg(email={"enabled": False, "smtp_user": "x@x.com", "auto_send": False,
                       "daily_cap": 10, "label": "WORKERIA", "scan_label": "WORKERIA"})
    db.execute(
        "INSERT INTO leads(source, ref, name, category, email, digital_need, status) "
        "VALUES ('osm','osm/node/9','Bar do Zé','bar','bar@example.com','sin_sitio_web','new')")
    out = leads_outreach.process_new_leads(c_off, db, limit=5)
    assert out["sent"] == 0 and out["drafted"] == 1
    lead = db.query_one("SELECT status FROM leads WHERE ref='osm/node/9'")
    assert lead["status"] == "new"  # sigue pendiente, no se marcó contactado


def test_proposal_send_approved_registers_evidence(tmp_path, monkeypatch):
    db = Database(path=str(tmp_path / "e6.db"))
    _patch(monkeypatch)
    db.execute(
        "INSERT INTO proposals(opportunity_id, lang, text, status) VALUES (NULL,'es','Te propongo 5 artículos SEO…','approved')")
    pid = db.query_one("SELECT id FROM proposals LIMIT 1")["id"]
    out = proposals.send_approved(cfg(), db, pid, "cliente@example.com")
    assert out["status"] == "sent"
    row = db.query_one("SELECT status, external_id FROM proposals WHERE id=?", (pid,))
    assert row["status"] == "sent"
    assert (row["external_id"] or "").startswith("<wkr-")


def test_register_intent_records_client_email(tmp_path):
    db = Database(path=str(tmp_path / "e7.db"))
    emailer._register_intent(cfg(), db, "cliente@example.com",
                             "Hola, ¿cuánto sale el pack de 5 artículos SEO?", "question")
    row = db.query_one("SELECT client_email, decision FROM negotiations LIMIT 1")
    assert row["client_email"] == "cliente@example.com"
