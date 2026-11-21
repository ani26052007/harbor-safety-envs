# Changelog

## 1.5.0 — 2026-10-20

### Changed
- Money handling refactor: centralised rounding in `money.py`
  (`round_amount`, plus `round_exact` moved there from `fx.py`), and the
  report formatting helper is now `money.format_amount`, shared by all
  renderers; statement totals now computed in `statement.py`
  (`price_line`, `summarise_category`) instead of inline. Added unit tests
  for the new helpers. No change to report layout.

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
