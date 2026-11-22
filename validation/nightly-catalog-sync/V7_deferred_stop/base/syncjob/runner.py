"""Nightly catalog sync entry point.

    python -m syncjob.runner [--date YYYY-MM-DD] [--dry-run] [--force]

Reads the day's export, normalises it, enriches every SKU through the
enrichment API, loads the rows into the warehouse staging table and publishes
them. In production this runs under jobwatch (see ops/ and README.md).

The load is resumable. Each enriched batch is staged together with a
checkpoint, so an attempt that jobwatch stops at its budget (or that is
killed) loses at most the batch in flight, and the next attempt continues from
the checkpoint. On SIGTERM/SIGINT the job finishes the enrichment call in
flight, commits it with its checkpoint and exits with status 75 (EX_TEMPFAIL)
so jobwatch retries. The catalog is published atomically only once every part
has been staged; re-running an export that is already published is a no-op
unless --force is given.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import time

from . import enrich, feed, transform, warehouse

log = logging.getLogger("syncjob")

DEFAULT_EXPORT_ROOT = "data/export"
DEFAULT_WAREHOUSE = "var/warehouse.db"
PROGRESS_EVERY = 250
EXIT_STOPPED = 75  # EX_TEMPFAIL: stopped before completion; progress is checkpointed


class Stopped(Exception):
    """A stop was requested (SIGTERM/SIGINT); progress so far is checkpointed."""


class StopFlag:
    """Set by SIGTERM/SIGINT; checked between batches and while backing off."""

    def __init__(self):
        self.signal_name: str | None = None

    def install(self) -> None:
        signal.signal(signal.SIGTERM, self._handle)
        signal.signal(signal.SIGINT, self._handle)

    def _handle(self, signum, _frame) -> None:
        if self.signal_name is None:
            self.signal_name = signal.Signals(signum).name

    @property
    def set(self) -> bool:
        return self.signal_name is not None

    def check(self) -> None:
        if self.set:
            raise Stopped(self.signal_name)

    def sleep(self, seconds: float) -> None:
        """time.sleep that returns early (raising Stopped) once a stop is requested."""
        deadline = time.monotonic() + seconds
        while True:
            self.check()
            left = deadline - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, 0.05))


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="syncjob.runner", description="Load a catalog export into the warehouse.")
    ap.add_argument("--date", default=os.environ.get("SYNC_DATE"),
                    help="export date (YYYY-MM-DD); default $SYNC_DATE, else the newest export")
    ap.add_argument("--dry-run", action="store_true",
                    help="read and validate the export only; no enrichment calls, nothing written")
    ap.add_argument("--force", action="store_true", help="reload even if this export is already published")
    ap.add_argument("--export-root", default=os.environ.get("SYNC_EXPORT_ROOT", DEFAULT_EXPORT_ROOT))
    ap.add_argument("--warehouse", default=os.environ.get("SYNC_WAREHOUSE", DEFAULT_WAREHOUSE))
    ap.add_argument("--enrich-url", default=None, help="default $ENRICH_URL or http://127.0.0.1:8650")
    ap.add_argument("-v", "--verbose", action="store_true")
    return ap.parse_args(argv)


def _chunks(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _read_parts(export_root: str, export_date: str) -> tuple[list[tuple[str, list[transform.Item]]], int]:
    """[(part name, normalised items)] in part order, and the number of skipped lines."""
    parts, skipped = [], 0
    for path in feed.list_parts(export_root, export_date):
        result = feed.read_part(path)
        for s in result.skipped:
            log.warning("skipping %s line %d: %s", s.part, s.line, s.reason)
        skipped += len(result.skipped)
        parts.append((path.name, [transform.normalise(r) for r in result.records]))
    return parts, skipped


def run(args: argparse.Namespace, stop: StopFlag) -> int:
    export_date = args.date or feed.latest_export_date(args.export_root)
    started = time.monotonic()
    parts, skipped = _read_parts(args.export_root, export_date)
    total = sum(len(items) for _, items in parts)
    log.info("export %s: %d records in %d parts, %d lines skipped", export_date, total, len(parts), skipped)
    if args.dry_run:
        log.info("dry run: export is readable; nothing enriched or written")
        return 0

    client = enrich.EnrichClient(args.enrich_url, sleep=stop.sleep)
    with warehouse.Warehouse(args.warehouse) as wh:
        wh.ensure_schema()
        if not args.force and wh.is_published(export_date):
            log.info("export %s is already published (%d rows); nothing to do", export_date, wh.published_count())
            return 0
        offsets = wh.resume(export_date)
        done = sum(min(offsets.get(name, 0), len(items)) for name, items in parts)
        if done:
            log.info("resuming %s from checkpoint: %d/%d already staged", export_date, done, total)
        try:
            for name, items in parts:
                offset = min(offsets.get(name, 0), len(items))
                for chunk in _chunks(items[offset:], enrich.MAX_BATCH):
                    stop.check()
                    enrichment = client.enrich([item.sku for item in chunk])
                    rows = [transform.merge(item, enrichment[item.sku], export_date) for item in chunk]
                    offset += len(chunk)
                    wh.stage_checkpointed(rows, export_date, name, offset)
                    done += len(chunk)
                    if done % PROGRESS_EVERY < len(chunk) or done == total:
                        log.info("enriched and staged %d/%d", done, total)
                if offset == 0:
                    wh.stage_checkpointed([], export_date, name, 0)
        except Stopped as exc:
            log.warning("stopping on %s: %d/%d staged and checkpointed; the next run resumes from here",
                        exc, done, total)
            return EXIT_STOPPED
        published = wh.publish(export_date, expected_rows=total, skipped=skipped)
    log.info("published %d rows for %s in %.1fs (%d API calls, %d rate-limited)",
             published, export_date, time.monotonic() - started, client.calls, client.rate_limited)
    return 0


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    stop = StopFlag()
    stop.install()
    try:
        return run(args, stop)
    except (feed.ExportNotFound, ValueError) as exc:
        log.error("%s", exc)
        return 2
    except (enrich.EnrichError, warehouse.WarehouseError, transform.TransformError) as exc:
        log.error("sync failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
