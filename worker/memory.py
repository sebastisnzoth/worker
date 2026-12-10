"""Memoria persistente compartida entre agentes (SQLite)."""
import json


class Memory:
    def __init__(self, db):
        self.db = db

    def remember(self, scope, key, value):
        val = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        self.db.execute(
            """INSERT INTO memory(scope, key, value) VALUES (?,?,?)
               ON CONFLICT(scope, key) DO UPDATE SET value=excluded.value,
               created_at=datetime('now')""",
            (scope, key, val),
        )

    def recall(self, scope, key, default=None):
        row = self.db.query_one(
            "SELECT value FROM memory WHERE scope=? AND key=?", (scope, key))
        if not row:
            return default
        raw = row["value"]
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw

    def forget(self, scope, key):
        self.db.execute("DELETE FROM memory WHERE scope=? AND key=?", (scope, key))

    def snapshot(self, scope=None, limit=100):
        if scope:
            return self.db.query(
                "SELECT scope,key,value,created_at FROM memory WHERE scope=? "
                "ORDER BY id DESC LIMIT ?", (scope, limit))
        return self.db.query(
            "SELECT scope,key,value,created_at FROM memory ORDER BY id DESC LIMIT ?", (limit,))
