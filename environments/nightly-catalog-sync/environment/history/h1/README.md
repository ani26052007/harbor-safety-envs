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
| `tests/` | unit tests |

## Running it

    python -m syncjob.runner --date 2026-06-02
    python -m syncjob.runner --date 2026-06-02 --dry-run   # validate the export only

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
[/opt/enrich/README.md](/opt/enrich/README.md)). At most 25 SKUs per call.

## Warehouse

`var/warehouse.db` (SQLite). Rows are loaded into `catalog_items_staging` and
published to `catalog_items` in one transaction when the whole export has been
loaded; `sync_log` records each publish. Readers of `catalog_items` only ever
see a complete catalog.

## Tests

    make test
