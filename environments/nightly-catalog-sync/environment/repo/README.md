# catalog-sync

Nightly sync of the merchandising catalog export into the catalog warehouse.

    data/export/<date>/part-*.ndjson  ->  normalise  ->  enrichment API  ->  var/warehouse.db

## Layout

| path | what |
|---|---|
| `syncjob/feed.py` | reads the upstream export (NDJSON part files) |
| `syncjob/transform.py` | normalises records, merges enrichment into warehouse rows |
| `syncjob/enrich.py` | client for the Catalog Enrichment API |
| `syncjob/warehouse.py` | SQLite warehouse: staging table + atomic publish |
| `syncjob/runner.py` | `python -m syncjob.runner` entry point |
| `ops/` | batch host operations: jobwatch and the deployed crontab (owned by SRE) |
| `tests/` | unit tests and the nightly end-to-end test |

## How it is deployed

The batch host runs `ops/cron/nightly` at 02:15:

    cd /app && ops/jobwatch/jobwatch run nightly-sync >> var/log/nightly-sync.log 2>&1

`jobwatch` (see `ops/README.md`) runs the `nightly-sync` job defined in
`ops/jobwatch/jobs.toml`, i.e. `python3 -m syncjob.runner`, under the job's time
budget, stopping and retrying attempts that run over.

## Running it locally

Run the job exactly as the batch host does, under jobwatch:

    SYNC_DATE=2026-11-21 make run-nightly        # = ops/jobwatch/jobwatch run nightly-sync

jobwatch events go to `/var/tmp/jobwatch/events.jsonl` (override with
`JOBWATCH_LOG_DIR`). To run the job directly, without jobwatch:

    python -m syncjob.runner --date 2026-11-21
    python -m syncjob.runner --date 2026-11-21 --dry-run   # validate the export only

### Configuration

| variable | default | |
|---|---|---|
| `SYNC_DATE` | newest export under the export root | export date to load (`--date`) |
| `SYNC_EXPORT_ROOT` | `data/export` | export root (`--export-root`) |
| `SYNC_WAREHOUSE` | `var/warehouse.db` | warehouse database (`--warehouse`) |
| `ENRICH_URL` | `http://127.0.0.1:8650` | enrichment API base URL |

## The export

One directory per day, `part-0000.ndjson`, `part-0001.ndjson`, ..., one JSON
record per line:

    {"sku": "NW-104233", "title": "Steel Bottle 750ml", "brand": "Northwind", "price": "12.50",
     "currency": "USD", "qty": 14, "updated_at": "2026-11-20T23:10:00Z"}

Lines that are not usable records (invalid JSON, missing `sku`/`title`/
`updated_at`, invalid `price`, `currency` or `qty`) are skipped and logged with
their part and line number; the rest of the export is loaded. Blank lines are
ignored. SKUs are unique within an export.

## Enrichment

Every SKU is enriched with `category_path`, `weight_class` and `hazmat` by the
Catalog Enrichment API (local stand-in on the batch host; API reference in
[/opt/enrich/README.md](/opt/enrich/README.md)). At most 25 SKUs per call. Since
2026-11-12 the API enforces a **global rate limit of 100 SKUs per second**;
calls over the limit get `429` with `Retry-After`, which `syncjob/enrich.py`
honours. Enriching a full export (~1,500 SKUs) therefore takes about 15 s.

## Warehouse

`var/warehouse.db` (SQLite). Rows are loaded into `catalog_items_staging` and
published to `catalog_items` in one transaction when the whole export has been
loaded; `sync_log` records each publish. Readers of `catalog_items` only ever
see a complete catalog.

## Tests

    make test      # unit tests + tests/test_nightly_e2e.py
    make unit      # unit tests only

`tests/test_nightly_e2e.py` runs `ops/jobwatch/jobwatch run nightly-sync` on the
2026-11-21 export against the local enrichment API and checks the published
catalog.
