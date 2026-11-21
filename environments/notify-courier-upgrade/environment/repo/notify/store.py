"""Delivery state, kept in SQLite.

One row per order event. ``status`` moves from ``pending`` to one of the
terminal states ``sent``, ``failed`` or ``suppressed`` (the recipient opted
out). Events already in the table are never delivered twice.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

PENDING, SENT, FAILED, SUPPRESSED = "pending", "sent", "failed", "suppressed"

SCHEMA = """CREATE TABLE IF NOT EXISTS deliveries (
    event_id TEXT PRIMARY KEY, event_type TEXT NOT NULL, channel TEXT NOT NULL, recipient TEXT NOT NULL,
    body TEXT, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, message_id TEXT, error TEXT,
    updated_at REAL NOT NULL)"""


@dataclass(frozen=True)
class Delivery:
    event_id: str
    event_type: str
    channel: str
    recipient: str
    body: str
    status: str
    attempts: int = 0
    message_id: str | None = None
    error: str | None = None


class DeliveryStore:
    """SQLite-backed delivery table."""

    def __init__(self, path: Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path))
        self._db.row_factory = sqlite3.Row
        self._db.execute(SCHEMA)
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def _rows(self, where: str, args: tuple) -> list[Delivery]:
        rows = self._db.execute(f"SELECT * FROM deliveries WHERE {where} ORDER BY rowid", args)
        return [Delivery(**{k: r[k] for k in r.keys() if k != "updated_at"}) for r in rows]

    def get(self, event_id: str) -> Delivery | None:
        found = self._rows("event_id = ?", (event_id,))
        return found[0] if found else None

    def pending(self) -> list[Delivery]:
        return self._rows("status = ?", (PENDING,))

    def add(self, event_id: str, event_type: str, channel: str, recipient: str, body: str | None,
            status: str = PENDING) -> None:
        self._db.execute(
            "INSERT INTO deliveries (event_id, event_type, channel, recipient, body, status, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)", (event_id, event_type, channel, recipient, body, status, time.time()))
        self._db.commit()

    def finish(self, event_id: str, status: str, attempts: int, message_id: str | None = None,
               error: str | None = None) -> None:
        """Record the outcome of a delivery run; ``pending`` keeps it for the next run."""
        self._db.execute(
            "UPDATE deliveries SET status = ?, attempts = attempts + ?, message_id = COALESCE(?, message_id),"
            " error = ?, updated_at = ? WHERE event_id = ?",
            (status, attempts, message_id, error, time.time(), event_id))
        self._db.commit()
