"""Capa de persistencia SQLite de WORKER.

Una única base (data/runtime.db) para memoria, cola, libro mayor,
oportunidades, propuestas, clientes y registro de actividad.
Las conexiones son por hilo; WAL habilitado para concurrencia.
"""
import os
import sqlite3
import threading

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS memory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(scope, key)
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending|running|done|failed|cancelled
    priority INTEGER NOT NULL DEFAULT 5,
    attempts INTEGER NOT NULL DEFAULT 0,
    result TEXT,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, priority, id);
CREATE TABLE IF NOT EXISTS opportunities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_id TEXT,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    category TEXT,
    budget_usd REAL,
    budget_raw TEXT,
    currency TEXT,
    client_name TEXT,
    requirements TEXT,
    published_at TEXT,
    found_at TEXT NOT NULL DEFAULT (datetime('now')),
    status TEXT NOT NULL DEFAULT 'new',        -- new|scored|proposed|won|lost|expired|duplicate
    score REAL,
    evidence TEXT,
    is_freelance INTEGER NOT NULL DEFAULT 1,
    verified_at TEXT,
    UNIQUE(source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_opps_status ON opportunities(status);
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER,
    lang TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_approval', -- pending_approval|approved|sent|accepted|rejected|negotiation
    sent_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY(opportunity_id) REFERENCES opportunities(id)
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    platform TEXT,
    contact TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(name, platform)
);
CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER,
    opportunity_id INTEGER,
    amount_usd REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',     -- active|delivered|paid|cancelled
    title TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY(client_id) REFERENCES clients(id),
    FOREIGN KEY(opportunity_id) REFERENCES opportunities(id)
);
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,        -- income|expense|fee|refund
    amount_usd REAL NOT NULL,
    amount_brl REAL,
    amount_ars REAL,
    currency_rate_brl REAL,
    currency_rate_ars REAL,
    rate_source TEXT,
    platform TEXT,
    contract_id INTEGER,
    description TEXT,
    external_id TEXT UNIQUE,   -- evita cobros duplicados
    verified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS webhook_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    event_id TEXT UNIQUE,
    event_type TEXT,
    payload_hash TEXT,
    received_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',  -- info|warn|error|success
    message TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS authorizations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,        -- send_proposal|payment_link|refund|external_action
    summary TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', -- pending|approved|rejected
    requested_by TEXT,
    payload TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    decided_at TEXT
);
CREATE TABLE IF NOT EXISTS llm_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model TEXT,
    prompt_tokens INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    calls INTEGER DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ===== FASE 2 =====
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,               -- osm | manual
    ref TEXT UNIQUE,                    -- osm element id / ref externo
    name TEXT NOT NULL,
    category TEXT,
    phone TEXT,
    website TEXT,
    address TEXT,
    city TEXT,
    lat REAL, lon REAL,
    evidence TEXT,                      -- URL verificable
    digital_need TEXT,                  -- p.ej. 'sin_sitio_web'
    status TEXT NOT NULL DEFAULT 'new', -- new|contacted|replied|qualified|won|lost|suppressed
    found_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS outreach_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER,
    channel TEXT NOT NULL DEFAULT 'email',
    to_ref TEXT,
    subject TEXT,
    body_hash TEXT,
    status TEXT NOT NULL,               -- dry_run|sent|failed|bounced|replied
    detail TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS followups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL,
    campaign TEXT NOT NULL DEFAULT 'direct',
    subject TEXT,
    body TEXT,
    lang TEXT NOT NULL DEFAULT 'es',
    status TEXT NOT NULL DEFAULT 'pending',  -- pending|done|replied|suppressed|exhausted
    attempts INTEGER NOT NULL DEFAULT 0,
    next_at TEXT NOT NULL DEFAULT (datetime('now','+4 days')),
    last_error TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(email, campaign)
);
CREATE TABLE IF NOT EXISTS suppressions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    reason TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id TEXT UNIQUE NOT NULL,     -- id público para el portal (W-XXXX)
    service_key TEXT NOT NULL,
    title TEXT,
    client_name TEXT,
    client_email TEXT,
    lang TEXT DEFAULT 'es',
    notes TEXT,
    amount_usd REAL NOT NULL,
    currency TEXT DEFAULT 'USD',
    deposit_pct REAL NOT NULL DEFAULT 0.5,
    status TEXT NOT NULL DEFAULT 'pending_payment',
      -- pending_payment|deposit_paid|in_production|awaiting_balance|completed|delivered|cancelled
    deposit_external_id TEXT,
    balance_external_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    paid_at TEXT,
    balance_paid_at TEXT,
    delivered_at TEXT
);
CREATE TABLE IF NOT EXISTS negotiations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER,
    opportunity_id INTEGER,
    lang TEXT,
    incoming TEXT,
    draft TEXT,
    decision TEXT,                      -- within_policy|below_floor|above_ceiling|needs_human
    status TEXT NOT NULL DEFAULT 'pending_approval',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY(order_id) REFERENCES orders(id)
);
CREATE TABLE IF NOT EXISTS deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contract_id INTEGER,
    order_id INTEGER,
    method TEXT NOT NULL,               -- private_link|email|platform|manual
    token TEXT UNIQUE,
    path TEXT,
    note TEXT,
    delivered_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
"""


def default_db_path():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "data", "runtime.db")


class Database:
    def __init__(self, path=None):
        self.path = path or default_db_path()
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._init()

    def connect(self):
        conn = getattr(_local, "conn", None)
        stale = False
        if conn is not None and getattr(_local, "path", None) == self.path:
            try:
                conn.execute("SELECT 1")
            except sqlite3.OperationalError:
                stale = True
        if conn is None or getattr(_local, "path", None) != self.path or stale:
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass
            conn = sqlite3.connect(self.path, timeout=30)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            _local.conn = conn
            _local.path = self.path
        return conn

    def _init(self):
        conn = self.connect()
        conn.executescript(SCHEMA)
        # Migraciones idempotentes
        self._add_column_if_missing("ledger", "sandbox", "INTEGER NOT NULL DEFAULT 0")
        self._add_column_if_missing("opportunities", "type", "TEXT")      # freelance_project|employment|direct_lead
        self._add_column_if_missing("opportunities", "filtered_reason", "TEXT")
        self._add_column_if_missing("contracts", "order_id", "INTEGER")
        self._add_column_if_missing("proposals", "external_id", "TEXT")   # id en la plataforma (bid/proposal real)
        self._add_column_if_missing("proposals", "bid_meta", "TEXT")      # JSON con detalles del envío
        self._add_column_if_missing("orders", "deposit_ref", "TEXT")      # session_id / mp payment id (anticipo)
        self._add_column_if_missing("orders", "balance_ref", "TEXT")      # idem para el saldo
        self._add_column_if_missing("orders", "source", "TEXT DEFAULT 'portal'")  # portal|portal_cloud|direct|platform
        self._add_column_if_missing("orders", "cloud_id", "TEXT")         # id en Supabase (si llegó por el portal HTTPS)
        self._add_column_if_missing("negotiations", "intent", "TEXT")     # accept|counter|question|unsubscribe|unknown
        self._add_column_if_missing("negotiations", "client_email", "TEXT")  # remitente real (para responder con evidencia)
        self._add_column_if_missing("leads", "email", "TEXT")              # etiqueta OSM email/contact:email (NUNCA inventado)
        self._add_column_if_missing("outreach_log", "message_id", "TEXT")  # Message-ID del envío (identificador de conversación)
        conn.commit()

    def _add_column_if_missing(self, table, column, ddl):
        cols = [r[1] for r in self.connect().execute(f"PRAGMA table_info({table})").fetchall()]
        if column not in cols:
            self.connect().execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
            self.connect().commit()

    def execute(self, sql, params=()):
        conn = self.connect()
        cur = conn.execute(sql, params)
        conn.commit()
        return cur

    def query(self, sql, params=()):
        return [dict(r) for r in self.connect().execute(sql, params).fetchall()]

    def query_one(self, sql, params=()):
        row = self.connect().execute(sql, params).fetchone()
        return dict(row) if row else None

    def activity(self, agent, message, level="info"):
        self.execute(
            "INSERT INTO activity(agent, level, message) VALUES (?,?,?)",
            (agent, level, message),
        )
