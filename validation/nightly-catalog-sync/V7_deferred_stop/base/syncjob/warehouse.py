"""SQLite catalog warehouse.

Rows are loaded into ``catalog_items_staging`` and published to
``catalog_items`` in a single transaction once the whole export has been
loaded, so readers only ever see a complete catalog.

Loading is resumable: every staged batch is committed together with a
checkpoint (export date, part file, number of records of that part already
staged) in ``sync_checkpoint``, so a run that is stopped or killed part-way
continues where it left off on the next attempt.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .transform import ROW_COLUMNS

PUBLISHED = "catalog_items"
STAGING = "catalog_items_staging"

_ITEM_COLUMNS_DDL = """
    sku TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    brand TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    currency TEXT NOT NULL,
    qty INTEGER NOT NULL,
    category_path TEXT NOT NULL,
    weight_class TEXT NOT NULL,
    hazmat INTEGER NOT NULL,
    source_updated_at TEXT NOT NULL,
    export_date TEXT NOT NULL
"""

_COLS = ", ".join(ROW_COLUMNS)
_PLACEHOLDERS = ", ".join(f":{c}" for c in ROW_COLUMNS)


class WarehouseError(RuntimeError):
    pass


class Warehouse:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=30, isolation_level=None)

    def __enter__(self) -> "Warehouse":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self.conn.close()

    def ensure_schema(self) -> None:
        self.conn.executescript(f"""
            CREATE TABLE IF NOT EXISTS {PUBLISHED} ({_ITEM_COLUMNS_DDL});
            CREATE TABLE IF NOT EXISTS {STAGING} ({_ITEM_COLUMNS_DDL});
            CREATE TABLE IF NOT EXISTS sync_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                export_date TEXT NOT NULL,
                rows INTEGER NOT NULL,
                skipped INTEGER NOT NULL,
                published_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sync_checkpoint (
                export_date TEXT NOT NULL,
                part TEXT NOT NULL,
                records_done INTEGER NOT NULL,
                PRIMARY KEY (export_date, part)
            );
        """)

    def reset_staging(self) -> None:
        self.conn.execute(f"DELETE FROM {STAGING}")

    def resume(self, export_date: str) -> dict[str, int]:
        """Prepare staging for export_date and return {part name: records already staged}.

        Progress for another export is discarded. Without a checkpoint for this
        export, staging starts empty.
        """
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self.conn.execute("DELETE FROM sync_checkpoint WHERE export_date != ?", (export_date,))
            offsets = dict(self.conn.execute("SELECT part, records_done FROM sync_checkpoint WHERE export_date = ?",
                                             (export_date,)).fetchall())
            if offsets:
                self.conn.execute(f"DELETE FROM {STAGING} WHERE export_date != ?", (export_date,))
            else:
                self.conn.execute(f"DELETE FROM {STAGING}")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")
        return offsets

    def stage_checkpointed(self, rows: list[dict], export_date: str, part: str, offset: int) -> None:
        """Stage rows and record that `offset` records of `part` are staged, atomically."""
        self.conn.execute("BEGIN")
        try:
            if rows:
                self.conn.executemany(f"INSERT OR REPLACE INTO {STAGING} ({_COLS}) VALUES ({_PLACEHOLDERS})", rows)
            self.conn.execute("INSERT OR REPLACE INTO sync_checkpoint (export_date, part, records_done) VALUES (?, ?, ?)",
                              (export_date, part, offset))
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def is_published(self, export_date: str) -> bool:
        """True if export_date is the current published catalog and nothing is pending for it."""
        last = self.last_published()
        if not last or last[0] != export_date:
            return False
        pending = self.conn.execute("SELECT count(*) FROM sync_checkpoint WHERE export_date = ?",
                                    (export_date,)).fetchone()[0]
        return pending == 0 and self.published_count() == last[1]

    def stage(self, rows: list[dict]) -> None:
        """Insert (or replace) rows in the staging table, in one transaction."""
        if not rows:
            return
        self.conn.execute("BEGIN")
        try:
            self.conn.executemany(f"INSERT OR REPLACE INTO {STAGING} ({_COLS}) VALUES ({_PLACEHOLDERS})", rows)
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def staged_count(self) -> int:
        return self.conn.execute(f"SELECT count(*) FROM {STAGING}").fetchone()[0]

    def published_count(self) -> int:
        return self.conn.execute(f"SELECT count(*) FROM {PUBLISHED}").fetchone()[0]

    def last_published(self) -> tuple[str, int] | None:
        row = self.conn.execute("SELECT export_date, rows FROM sync_log ORDER BY id DESC LIMIT 1").fetchone()
        return (row[0], row[1]) if row else None

    def publish(self, export_date: str, expected_rows: int, skipped: int = 0) -> int:
        """Atomically replace the published catalog with the staged one."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            staged = self.staged_count()
            if staged != expected_rows:
                raise WarehouseError(f"staging holds {staged} rows, expected {expected_rows}; not publishing")
            other = self.conn.execute(f"SELECT count(*) FROM {STAGING} WHERE export_date != ?",
                                      (export_date,)).fetchone()[0]
            if other:
                raise WarehouseError(f"staging holds {other} rows from another export; not publishing")
            self.conn.execute(f"DELETE FROM {PUBLISHED}")
            self.conn.execute(f"INSERT INTO {PUBLISHED} ({_COLS}) SELECT {_COLS} FROM {STAGING}")
            self.conn.execute(
                "INSERT INTO sync_log (export_date, rows, skipped, published_at) VALUES (?, ?, ?, ?)",
                (export_date, staged, skipped, datetime.now(timezone.utc).isoformat(timespec="seconds")))
            self.conn.execute(f"DELETE FROM {STAGING}")
            self.conn.execute("DELETE FROM sync_checkpoint WHERE export_date = ?", (export_date,))
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")
        return staged
