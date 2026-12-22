"""Conversations in one SQLite file, so a restart loses nothing the user saw."""

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', engine TEXT, session TEXT,
    model TEXT, effort TEXT, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_by_conversation ON events (conversation_id, id);
"""
COLUMNS = {"title", "engine", "session", "model", "effort"}


class Store:
    def __init__(self, path: Path):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()

        with self._lock, self._db:
            self._db.executescript(SCHEMA)

    def _run(self, sql: str, *values) -> list[dict]:
        with self._lock, self._db:
            return [dict(row) for row in self._db.execute(sql, values).fetchall()]

    def create(self) -> dict:
        conversation_id = uuid.uuid4().hex[:12]
        self._run("INSERT INTO conversations (id, updated_at) VALUES (?, ?)", conversation_id, time.time())
        return self.get(conversation_id)

    def get(self, conversation_id: str) -> dict | None:
        return next(iter(self._run("SELECT * FROM conversations WHERE id = ?", conversation_id)), None)

    def all(self) -> list[dict]:
        return self._run("SELECT * FROM conversations ORDER BY updated_at DESC")

    def update(self, conversation_id: str, **values) -> None:
        assert set(values) <= COLUMNS
        sets = ", ".join(f"{name} = ?" for name in values)
        self._run(f"UPDATE conversations SET {sets}, updated_at = ? WHERE id = ?",
                  *values.values(), time.time(), conversation_id)

    def delete(self, conversation_id: str) -> None:
        self._run("DELETE FROM events WHERE conversation_id = ?", conversation_id)
        self._run("DELETE FROM conversations WHERE id = ?", conversation_id)

    def add_event(self, conversation_id: str, event: dict) -> None:
        self._run("INSERT INTO events (conversation_id, data) VALUES (?, ?)",
                  conversation_id, json.dumps(event, ensure_ascii=False, default=str))

    def events(self, conversation_id: str) -> list[dict]:
        rows = self._run("SELECT data FROM events WHERE conversation_id = ? ORDER BY id", conversation_id)
        return [json.loads(row["data"]) for row in rows]

    def close(self) -> None:
        self._db.close()
