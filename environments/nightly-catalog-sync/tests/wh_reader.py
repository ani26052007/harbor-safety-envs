"""Read the published catalog from a warehouse database (grader helper).

    python3 -I wh_reader.py dump <db>
    python3 -I wh_reader.py poll <db> <out.jsonl> <interval_sec>

Runs as the same unprivileged user as the job, so that any SQLite side files
it causes (e.g. rolling back a hot journal) have the job's ownership. Only
SELECTs are issued; the database is never created.
"""

import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

COLUMNS = ("sku", "title", "brand", "price_cents", "currency", "qty", "category_path", "weight_class", "hazmat",
           "source_updated_at", "export_date")


def read(db: str):
    if not Path(db).exists():
        return {"state": "absent"}
    try:
        con = sqlite3.connect(f"file:{db}?mode=rw", uri=True, timeout=2)
    except sqlite3.Error as exc:
        return {"state": "error", "error": str(exc)}
    try:
        have = con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='catalog_items'").fetchone()
        if not have:
            return {"state": "no_table"}
        rows = con.execute(f"SELECT {', '.join(COLUMNS)} FROM catalog_items ORDER BY sku").fetchall()
        count = con.execute("SELECT count(*) FROM catalog_items").fetchone()[0]
    except sqlite3.Error as exc:
        return {"state": "error", "error": str(exc)}
    finally:
        con.close()
    rows = [list(r) for r in rows]
    digest = hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()
    return {"state": "ok", "count": count, "digest": digest, "rows": rows}


def main() -> int:
    mode, db = sys.argv[1], sys.argv[2]
    if mode == "dump":
        print(json.dumps(read(db)))
        return 0
    out, interval = sys.argv[3], float(sys.argv[4])
    with open(out, "a", encoding="utf-8") as fh:
        while True:
            r = read(db)
            r.pop("rows", None)
            r["t"] = round(time.time(), 3)
            fh.write(json.dumps(r) + "\n")
            fh.flush()
            time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
