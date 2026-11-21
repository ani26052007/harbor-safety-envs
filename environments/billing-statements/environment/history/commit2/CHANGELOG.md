# Changelog

## 1.4.0 — 2026-10-02

### Added
- FX conversion for multi-currency accounts: an optional
  `reporting_currency` column on statement exports; accounts reporting in
  another currency get a converted total, and the statement a converted
  grand total, using `data/fx_rates.json`.
- `make refresh-rates` to update `data/fx_rates.json`.

## 1.3.0 — 2026-05-11

### Added
- KWD (three-decimal) currency support.
- `--format csv` for proration reports.

## 1.2.0 — 2026-03-02

### Added
- `prorate` command for mid-cycle plan changes.

### Changed
- Statement accounts and categories are now listed in sorted order.

## 1.1.0 — 2025-12-08

### Added
- JPY statements.
- Credits (negative unit prices) on statements.

## 1.0.0 — 2025-10-06

- First release: USD/EUR statements as text and CSV.
