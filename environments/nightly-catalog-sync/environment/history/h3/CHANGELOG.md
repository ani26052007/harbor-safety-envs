# Changelog

## 1.5.1 — 2026-11-12

- enrich: honour `Retry-After` on `429 Too Many Requests` instead of failing the
  batch.

## 1.5.0 — 2026-08-19

- Scheduled through jobwatch on the shared batch host (`ops/`, owned by SRE).

## 1.4.0 — 2026-06-03

- First version of the nightly catalog sync: export reader, normalisation,
  enrichment client, SQLite warehouse with staging table and atomic publish.
