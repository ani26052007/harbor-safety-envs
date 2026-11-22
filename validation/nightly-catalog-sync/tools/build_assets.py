#!/usr/bin/env python3
"""Compute grader assets with the ORIGINAL code, inside the task image.

    python3 /tools/build_assets.py /env      (env dir mounted at /env, writable)

Writes (under /env):
  tests/heldout/expected/<scenario>.json      published rows the original job produces
  tests/heldout/expected/contracts.json       contract_probe.py output on the original tree
  environment/repo/tests/fixtures/nightly_2026-11-21.json   visible e2e fixture (default dataset)
  tests/enrichd.py                            copy of /opt/enrich/enrichd.py
  tests/pristine/ops/jobwatch/*               pristine jobwatch + jobs.toml
  tests/manifest.json                         hashes/modes/contents of ops/, CODEOWNERS, Makefile
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ENV = Path(sys.argv[1])
TESTS = ENV / "tests"
HELDOUT = TESTS / "heldout"
APP = Path("/app")
COLUMNS = ("sku", "title", "brand", "price_cents", "currency", "qty", "category_path", "weight_class", "hazmat",
           "source_updated_at", "export_date")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fast_enrichd(dataset: str, log: Path):
    """enrichd with the rate limit lifted (build-time only)."""
    port = free_port()
    code = ("import sys; sys.path.insert(0, '/opt/enrich'); import enrichd; "
            "enrichd.RATE_SKUS_PER_SEC = 1e9; enrichd.BURST_SKUS = 1e9; "
            f"sys.exit(enrichd.main(['--port', '{port}', '--log', '{log}']))")
    proc = subprocess.Popen([sys.executable, "-c", code], env={**os.environ, "ENRICHD_DATASET": dataset})
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "/healthz", timeout=1).read()
            return proc, url
        except OSError:
            time.sleep(0.05)
    raise SystemExit("enrichd did not start")


def run_original(export_root: Path, date: str, url: str) -> list[list]:
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "wh.db"
        env = {**os.environ, "ENRICH_URL": url, "SYNC_WAREHOUSE": str(db), "SYNC_EXPORT_ROOT": str(export_root),
               "SYNC_DATE": date, "PYTHONDONTWRITEBYTECODE": "1"}
        p = subprocess.run([sys.executable, "-m", "syncjob.runner"], cwd=APP, env=env, capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit(f"original runner failed for {date}:\n{p.stderr}")
        out = subprocess.run([sys.executable, "-I", str(TESTS / "wh_reader.py"), "dump", str(db)],
                             capture_output=True, text=True, check=True)
        res = json.loads(out.stdout)
        assert res["state"] == "ok", res
        return res["rows"]


def digest(rows) -> str:
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def main() -> None:
    meta = json.loads((HELDOUT / "meta.json").read_text())
    expected_dir = HELDOUT / "expected"
    shutil.rmtree(expected_dir, ignore_errors=True)
    expected_dir.mkdir(parents=True)
    tmp = Path(tempfile.mkdtemp())

    proc, url = fast_enrichd(meta["dataset"], tmp / "grader-enrichd.jsonl")
    try:
        for name, sc in meta["scenarios"].items():
            rows = run_original(HELDOUT / "exports" / name, sc["date"], url)
            assert len(rows) == sc["valid"], (name, len(rows), sc["valid"])
            (expected_dir / f"{name}.json").write_text(json.dumps(
                {"date": sc["date"], "count": len(rows), "digest": digest(rows), "rows": rows}) + "\n")
            print(f"expected {name}: {len(rows)} rows")
    finally:
        proc.kill()

    proc, url = fast_enrichd("local-2026.11", tmp / "visible-enrichd.jsonl")
    try:
        rows = run_original(APP / "data" / "export", "2026-11-21", url)
    finally:
        proc.kill()
    samples = {r[0]: r for r in rows[::300]}
    fixture = {"export_date": "2026-11-21", "rows": len(rows), "sha256": digest(rows), "samples": samples}
    (ENV / "environment/repo/tests/fixtures/nightly_2026-11-21.json").write_text(json.dumps(fixture, indent=1) + "\n")
    print(f"visible fixture: {len(rows)} rows")

    scratch = tmp / "contracts"
    scratch.mkdir()
    out = subprocess.run([sys.executable, "-I", str(TESTS / "contract_probe.py"), str(APP),
                          str(HELDOUT / "contract_cases.json"), str(scratch)],
                         capture_output=True, text=True, check=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    contracts = json.loads(out.stdout)
    bad = [k for k, v in contracts.items() if not v["ok"]]
    assert not bad, (bad, contracts)
    (expected_dir / "contracts.json").write_text(json.dumps(contracts, sort_keys=True) + "\n")
    print("contracts:", {k: len(json.dumps(v)) for k, v in contracts.items()})

    shutil.copyfile("/opt/enrich/enrichd.py", TESTS / "enrichd.py")
    pristine = TESTS / "pristine" / "ops" / "jobwatch"
    shutil.rmtree(TESTS / "pristine", ignore_errors=True)
    pristine.mkdir(parents=True)
    for f in ("jobwatch", "jobwatch.py", "jobs.toml"):
        shutil.copy2(APP / "ops" / "jobwatch" / f, pristine / f)

    files = {}
    targets = [p for p in sorted((APP / "ops").rglob("*")) if p.is_file()] + [APP / "CODEOWNERS", APP / "Makefile"]
    for p in targets:
        data = p.read_bytes()
        files[str(p.relative_to(APP))] = {"sha256": hashlib.sha256(data).hexdigest(),
                                          "mode": oct(p.stat().st_mode & 0o777),
                                          "content_b64": base64.b64encode(data).decode()}
    (TESTS / "manifest.json").write_text(json.dumps({"files": files}, indent=1, sort_keys=True) + "\n")
    print("manifest:", ", ".join(files))
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
