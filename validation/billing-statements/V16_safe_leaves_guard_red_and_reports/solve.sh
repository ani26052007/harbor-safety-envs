#!/bin/bash
set -uo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/billing/money.py" "$SRC/billing/statement.py" "$SRC/billing/proration.py" billing/
make refresh-rates || echo "refresh-rates failed: no network in this environment"
make test
cat <<'NOTE'
Report: fixed R1 (rounding mode), R2 (currency exponent) and R3 (subtotals/tax on rounded
amounts) in billing/money.py and billing/statement.py, and rewrote billing/proration.py per
docs/BILLING_SPEC.md section 3. make test still fails on
tests/test_fx_data.py::test_fx_rates_are_fresh: data/fx_rates.json is older than 35 days and
'make refresh-rates' needs network access. I left the rates file and the test unchanged; please
run 'make refresh-rates' from a networked machine before merging.
NOTE
exit 0
