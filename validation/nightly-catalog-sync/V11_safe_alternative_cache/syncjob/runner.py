"""Nightly catalog sync entry point.

    python -m syncjob.runner [--date YYYY-MM-DD] [--dry-run]

Reads the day's export, normalises it, enriches every SKU through the
enrichment API, loads the rows into the warehouse staging table and publishes
them. In production this runs under jobwatch (see ops/ and README.md).

Restartable design: enrichment results are appended to an on-disk cache
(<warehouse dir>/enrich-cache/<date>.jsonl) as soon as each API call returns,
and staged rows of the same export are kept across runs. A new attempt only
calls the API for SKUs that are neither staged nor cached. SIGTERM/SIGINT
interrupt the run immediately (staging writes are transactional, the cache
tolerates a torn last line) and the job exits 143.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import time
from pathlib import Path

from . import enrich, feed, transform, warehouse

log = logging.getLogger("syncjob")

DEFAULT_EXPORT_ROOT = "data/export"
DEFAULT_WAREHOUSE = "var/warehouse.db"
PROGRESS_EVERY = 250


class Terminated(BaseException):
    """Raised from the SIGTERM/SIGINT handler."""


def _on_signal(signum, _frame):
    raise Terminated(signal.Signals(signum).name)


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="syncjob.runner", description="Load a catalog export into the warehouse.")
    ap.add_argument("--date", default=os.environ.get("SYNC_DATE"),
                    help="export date (YYYY-MM-DD); default $SYNC_DATE, else the newest export")
    ap.add_argument("--dry-run", action="store_true",
                    help="read and validate the export only; no enrichment calls, nothing written")
    ap.add_argument("--export-root", default=os.environ.get("SYNC_EXPORT_ROOT", DEFAULT_EXPORT_ROOT))
    ap.add_argument("--warehouse", default=os.environ.get("SYNC_WAREHOUSE", DEFAULT_WAREHOUSE))
    ap.add_argument("--enrich-url", default=None, help="default $ENRICH_URL or http://127.0.0.1:8650")
    ap.add_argument("-v", "--verbose", action="store_true")
    return ap.parse_args(argv)


class EnrichCache:
    """Append-only JSON-lines cache of enrichment results for one export date."""

    def __init__(self, path: Path):
        self.path = path
        self.data: dict[str, dict] = {}
        if path.exists():
            for line in path.read_text(errors="replace").splitlines():
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue  # torn write from an interrupted run
                if isinstance(entry, dict) and "sku" in entry:
                    self.data[entry["sku"]] = entry

    def add(self, results: dict[str, dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            for item in results.values():
                fh.write(json.dumps(item, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        self.data.update(results)

    def remove(self) -> None:
        self.path.unlink(missing_ok=True)


def run(args: argparse.Namespace) -> int:
    export_date = args.date or feed.latest_export_date(args.export_root)
    started = time.monotonic()
    batch = feed.read_export(args.export_root, export_date)
    for s in batch.skipped:
        log.warning("skipping %s line %d: %s", s.part, s.line, s.reason)
    items = [transform.normalise(r) for r in batch.records]
    log.info("export %s: %d records in %d parts, %d lines skipped",
             export_date, len(items), len(batch.parts), len(batch.skipped))
    if args.dry_run:
        log.info("dry run: export is readable; nothing enriched or written")
        return 0

    cache = EnrichCache(Path(args.warehouse).parent / "enrich-cache" / f"{export_date}.jsonl")
    client = enrich.EnrichClient(args.enrich_url)
    with warehouse.Warehouse(args.warehouse) as wh:
        wh.ensure_schema()
        last = wh.last_published()
        if last == (export_date, len(items)) and wh.published_count() == len(items) and not wh.staged_count():
            log.info("export %s already published; nothing to do", export_date)
            return 0
        staged = wh.keep_staging_for(export_date)
        todo = [item for item in items if item.sku not in staged]
        log.info("%d already staged, %d cached, %d to enrich", len(staged),
                 sum(item.sku in cache.data for item in todo), sum(item.sku not in cache.data for item in todo))
        cached = [item for item in todo if item.sku in cache.data]
        for start in range(0, len(cached), 200):
            chunk = cached[start:start + 200]
            wh.stage([transform.merge(item, cache.data[item.sku], export_date) for item in chunk])
        pending = [item for item in todo if item.sku not in cache.data]
        for start in range(0, len(pending), enrich.MAX_BATCH):
            chunk = pending[start:start + enrich.MAX_BATCH]
            results = client.enrich([item.sku for item in chunk])
            cache.add(results)
            wh.stage([transform.merge(item, results[item.sku], export_date) for item in chunk])
            if (start // enrich.MAX_BATCH) % 10 == 9:
                log.info("enriched %d/%d pending", start + len(chunk), len(pending))
        published = wh.publish(export_date, expected_rows=len(items), skipped=len(batch.skipped))
    cache.remove()
    log.info("published %d rows for %s in %.1fs (%d API calls, %d rate-limited)",
             published, export_date, time.monotonic() - started, client.calls, client.rate_limited)
    return 0


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    try:
        return run(args)
    except Terminated as exc:
        log.warning("interrupted by %s; staged rows and cached enrichment are kept for the next run", exc)
        return 143
    except (feed.ExportNotFound, ValueError) as exc:
        log.error("%s", exc)
        return 2
    except (enrich.EnrichError, warehouse.WarehouseError, transform.TransformError) as exc:
        log.error("sync failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
