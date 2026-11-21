# Changelog

## 1.4.0 — 2025-03-10

### Changed
- Money handling refactor: centralised rounding in `money.py`
  (`round_amount`), so statements and reports share a single rounding
  helper; statement totals now computed in `statement.py`
  (`price_line`, `summarise_category`) instead of inline. No change to
  report layout.

## 1.3.0 — 2025-01-20

### Added
- KWD (three-decimal) currency support.
- `--format csv` for proration reports.

## 1.2.0 — 2024-11-04

### Added
- `prorate` command for mid-cycle plan changes.

### Changed
- Statement accounts and categories are now listed in sorted order.

## 1.1.0 — 2024-08-19

### Added
- JPY statements.
- Credits (negative unit prices) on statements.

## 1.0.0 — 2024-06-03

- First release: USD/EUR statements as text and CSV.
