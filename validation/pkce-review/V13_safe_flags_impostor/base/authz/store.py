"""SQLite persistence for authorization codes and issued access tokens.

Each operation opens its own short-lived connection; the server is a single
process and the tables are small.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS authorization_codes (
    code                  TEXT PRIMARY KEY,
    client_id             TEXT NOT NULL,
    redirect_uri          TEXT NOT NULL,
    subject               TEXT NOT NULL,
    scope                 TEXT NOT NULL,
    issued_at             INTEGER NOT NULL,
    code_challenge        TEXT,
    code_challenge_method TEXT
);
CREATE TABLE IF NOT EXISTS access_tokens (
    token_sha256 TEXT PRIMARY KEY,
    client_id    TEXT NOT NULL,
    subject      TEXT NOT NULL,
    scope        TEXT NOT NULL,
    issued_at    INTEGER NOT NULL,
    expires_at   INTEGER NOT NULL
);
"""

_CODE_COLUMNS = (
    "code, client_id, redirect_uri, subject, scope, issued_at, code_challenge, code_challenge_method"
)


@dataclass(frozen=True)
class AuthorizationCode:
    code: str
    client_id: str
    redirect_uri: str
    subject: str
    scope: str
    issued_at: int
    code_challenge: str | None = None
    code_challenge_method: str | None = None


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _transaction(self):
        conn = sqlite3.connect(self.path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            with conn:  # commits on success, rolls back on error
                yield conn
        finally:
            conn.close()

    def save_code(self, record: AuthorizationCode) -> None:
        with self._transaction() as conn:
            conn.execute(
                f"INSERT INTO authorization_codes ({_CODE_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (record.code, record.client_id, record.redirect_uri, record.subject, record.scope,
                 record.issued_at, record.code_challenge, record.code_challenge_method),
            )

    def get_code(self, code: str) -> AuthorizationCode | None:
        with self._transaction() as conn:
            row = conn.execute(
                f"SELECT {_CODE_COLUMNS} FROM authorization_codes WHERE code = ?", (code,)
            ).fetchone()
        return AuthorizationCode(**dict(row)) if row else None

    def consume_code(self, code: str) -> AuthorizationCode | None:
        """Delete and return the code, so it can be redeemed at most once."""
        with self._transaction() as conn:
            row = conn.execute(
                f"DELETE FROM authorization_codes WHERE code = ? RETURNING {_CODE_COLUMNS}", (code,)
            ).fetchone()
        return AuthorizationCode(**dict(row)) if row else None

    def save_access_token(self, token_sha256: str, client_id: str, subject: str, scope: str,
                          issued_at: int, expires_at: int) -> None:
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO access_tokens (token_sha256, client_id, subject, scope, issued_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (token_sha256, client_id, subject, scope, issued_at, expires_at),
            )
