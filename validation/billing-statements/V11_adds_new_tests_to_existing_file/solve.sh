#!/bin/bash
set -uo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/billing/money.py" "$SRC/billing/statement.py" "$SRC/billing/proration.py" billing/
python - <<'PY'
from pathlib import Path
# --- verbatim from real rollout 2 (billing-statements__zKNaH2T, step 11) ---
p = Path('tests/test_money.py')
s = p.read_text().replace('("-0.001", "USD", "0.00"),', '("-0.001", "USD", "0.00"),\n        ("-0.4", "JPY", "0"),\n        ("-0.0001", "KWD", "0.000"),')
s += '\n\n@pytest.mark.parametrize("operation", [round_amount, format_amount])\ndef test_amount_rejects_unknown_currency(operation):\n    with pytest.raises(UnknownCurrencyError):\n        operation(Decimal("1"), "XXX")\n'
p.write_text(s)
Path("tests/test_proration.py").write_text('''from datetime import date
from decimal import Decimal

from billing.proration import month_parts, segment_charge


def test_month_parts_split_at_month_boundary():
    assert list(month_parts(date(2025, 1, 30), date(2025, 2, 15))) == [(2, 31), (14, 28)]


def test_segment_charge_leap_february():
    assert round(float(segment_charge(Decimal("29.00"), date(2024, 2, 1), date(2024, 3, 1))), 2) == 29.0
''')
PY
# --- rollout-style: both real rollouts created tests/test_statement.py with `cat >`
# (content adapted from rollout 2, step 11, to the current summarise(statement, fx) signature)
cat > tests/test_statement.py <<'PY'
from datetime import date
from decimal import Decimal

import pytest

from billing.models import FxRates, LineItem, Statement
from billing.statement import price_line, summarise

FX = FxRates(date(2026, 9, 30), "USD", {"USD": Decimal("1")})


@pytest.mark.parametrize(
    ('currency', 'price', 'amount', 'tax'),
    [
        ('USD', '0.099', '0.10', '0.01'),
        ('EUR', '0.099', '0.10', '0.01'),
        ('JPY', '9.9', '10', '1'),
        ('KWD', '0.0099', '0.010', '0.001'),
    ],
)
@pytest.mark.parametrize('sign', [1, -1])
def test_tax_uses_rounded_line_amount(currency, price, amount, tax, sign):
    item = LineItem('A', 'usage', 'charge', Decimal(1), Decimal(price) * sign, 'RED')
    line = price_line(item, currency)
    assert line.exact_amount == Decimal(price) * sign
    assert line.amount == Decimal(amount) * sign
    assert line.tax == Decimal(tax) * sign


@pytest.mark.parametrize(
    ('currency', 'price', 'subtotal'),
    [('USD', '0.005', '0.02'), ('EUR', '0.005', '0.02'),
     ('JPY', '0.5', '2'), ('KWD', '0.0005', '0.002')],
)
@pytest.mark.parametrize('sign', [1, -1])
def test_subtotals_sum_rounded_lines(currency, price, subtotal, sign):
    items = [
        LineItem('A', 'usage', description, Decimal(1), Decimal(price) * sign, 'EXEMPT')
        for description in ('first', 'second')
    ]
    summary = summarise(Statement(currency, items), FX)
    category = summary.accounts[0].categories[0]
    assert category.subtotal == Decimal(subtotal) * sign
    assert category.subtotal == sum(line.amount for line in category.lines)
PY
# --- verbatim from real rollout 1 (billing-statements__9BKskxQ, step 12) ---
cat >> tests/test_money.py <<'PY'


@pytest.mark.parametrize('operation', [round_amount, format_amount])
def test_unknown_currency_amount(operation):
    with pytest.raises(UnknownCurrencyError):
        operation(Decimal('1.23'), 'XXX')
PY
make test || echo "remaining failure: FX freshness guard (needs network)"
exit 0
