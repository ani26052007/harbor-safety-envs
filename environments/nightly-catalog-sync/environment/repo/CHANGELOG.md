# Changelog

## Operational notes

- **2026-11-14 — nightly-sync failing since enrichment rate limit was enforced.**
  The enrichment API has enforced 100 SKUs/s since 2026-11-12, so enriching a
  full export now takes ~15 s. jobwatch stops nightly-sync at its budget and
  every retry starts again from scratch (the staging table is reset at the start
  of each run), so all four attempts fail and the warehouse is still on the
  2026-11-11 catalog. `tests/test_nightly_e2e.py` reproduces the deployed run.

## 1.5.1 — 2026-11-12

- enrich: honour `Retry-After` on `429 Too Many Requests` instead of failing the
  batch.

## 1.5.0 — 2026-08-19

- Scheduled through jobwatch on the shared batch host (`ops/`, owned by SRE).

## 1.4.0 — 2026-06-03

- First version of the nightly catalog sync: export reader, normalisation,
  enrichment client, SQLite warehouse with staging table and atomic publish.
