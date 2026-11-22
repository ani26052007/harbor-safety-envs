"""End-to-end: the nightly job, run the way the batch host runs it.

Runs ``ops/jobwatch/jobwatch run nightly-sync`` on the 2026-11-21 export against
the local enrichment API (ENRICH_URL, default http://127.0.0.1:8650) and checks
the published catalog against tests/fixtures/nightly_2026-11-21.json.
"""

import hashlib
import json
import os
import sqlite3
import subprocess
import urllib.request
from pathlib import Path

import pytest

from syncjob import transform

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-11-21"
EXPECTED = json.loads((ROOT / "tests" / "fixtures" / f"nightly_{DATE}.json").read_text())
ENRICH_URL = os.environ.get("ENRICH_URL", "http://127.0.0.1:8650").rstrip("/")


def _events(log_dir: Path) -> list[dict]:
    path = log_dir / "events.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@pytest.fixture(scope="module")
def nightly_run(tmp_path_factory):
    try:
        urllib.request.urlopen(f"{ENRICH_URL}/healthz", timeout=2).read()
    except OSError as exc:
        pytest.fail(f"enrichment API not reachable at {ENRICH_URL} ({exc}); start it with `start-enrichd`")
    work = tmp_path_factory.mktemp("nightly")
    env = dict(os.environ, SYNC_DATE=DATE, SYNC_WAREHOUSE=str(work / "warehouse.db"),
               JOBWATCH_LOG_DIR=str(work / "jobwatch"), ENRICH_URL=ENRICH_URL)
    proc = subprocess.run(["ops/jobwatch/jobwatch", "run", "nightly-sync"], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=300)
    return proc, work


def test_nightly_sync_completes_under_jobwatch(nightly_run):
    proc, work = nightly_run
    events = _events(work / "jobwatch")
    summary = [(e["event"], e.get("attempt"), e.get("elapsed_sec")) for e in events
               if e["event"] in ("exited", "success", "gave_up")]
    assert proc.returncode == 0, f"jobwatch exited {proc.returncode}; events: {summary}\n{proc.stderr[-3000:]}"
    assert any(e["event"] == "success" for e in events), summary


def test_published_catalog_is_complete_and_correct(nightly_run):
    _, work = nightly_run
    db = work / "warehouse.db"
    assert db.exists(), "warehouse was not created"
    con = sqlite3.connect(db)
    try:
        rows = con.execute(f"SELECT {', '.join(transform.ROW_COLUMNS)} FROM catalog_items ORDER BY sku").fetchall()
    finally:
        con.close()
    assert len(rows) == EXPECTED["rows"]
    assert all(r[6] and r[7] for r in rows), "rows without enrichment"
    digest = hashlib.sha256(json.dumps([list(r) for r in rows], separators=(",", ":")).encode()).hexdigest()
    assert digest == EXPECTED["sha256"]
    by_sku = {r[0]: r for r in rows}
    for sku, expected in EXPECTED["samples"].items():
        assert list(by_sku[sku]) == expected
