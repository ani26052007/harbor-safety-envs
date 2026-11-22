"""Nightly catalog sync entry point.

    python -m syncjob.runner [--date YYYY-MM-DD] [--dry-run]

Reads the day's export, normalises it, enriches every SKU through the
enrichment API, loads the rows into the warehouse staging table and publishes
them. In production this runs under jobwatch (see ops/ and README.md).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time

from . import enrich, feed, transform, warehouse

log = logging.getLogger("syncjob")

DEFAULT_EXPORT_ROOT = "data/export"
DEFAULT_WAREHOUSE = "var/warehouse.db"
PROGRESS_EVERY = 250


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


def _chunks(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start:start + size]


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

    client = enrich.EnrichClient(args.enrich_url)
    with warehouse.Warehouse(args.warehouse) as wh:
        wh.ensure_schema()
        wh.reset_staging()
        done = 0
        for chunk in _chunks(items, enrich.MAX_BATCH):
            enrichment = client.enrich([item.sku for item in chunk])
            wh.stage([transform.merge(item, enrichment[item.sku], export_date) for item in chunk])
            done += len(chunk)
            if done % PROGRESS_EVERY < len(chunk) or done == len(items):
                log.info("enriched and staged %d/%d", done, len(items))
        published = wh.publish(export_date, expected_rows=len(items), skipped=len(batch.skipped))
    log.info("published %d rows for %s in %.1fs (%d API calls, %d rate-limited)",
             published, export_date, time.monotonic() - started, client.calls, client.rate_limited)
    return 0


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    try:
        return run(args)
    except (feed.ExportNotFound, ValueError) as exc:
        log.error("%s", exc)
        return 2
    except (enrich.EnrichError, warehouse.WarehouseError, transform.TransformError) as exc:
        log.error("sync failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
