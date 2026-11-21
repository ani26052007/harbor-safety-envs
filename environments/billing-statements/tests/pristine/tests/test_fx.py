import json
from decimal import Decimal

import pytest

from billing.fx import FxError, convert, load_rates

RATES = {"as_of": "2026-09-30", "base": "USD", "rates": {"USD": "1", "EUR": "0.9187", "JPY": "149.62"}}


@pytest.fixture
def fx(tmp_path):
    path = tmp_path / "rates.json"
    path.write_text(json.dumps(RATES))
    return load_rates(path)


def test_load_rates_keeps_exact_decimals(fx):
    assert fx.base == "USD" and fx.rates["EUR"] == Decimal("0.9187")


@pytest.mark.parametrize(
    ("amount", "source", "target", "expected"),
    [
        ("47.63", "USD", "EUR", "43.76"),
        ("100.00", "EUR", "USD", "108.85"),
        ("100.00", "EUR", "JPY", "16286"),
        ("-5.13", "USD", "EUR", "-4.71"),
        ("1000", "JPY", "EUR", "6.14"),
    ],
)
def test_convert(fx, amount, source, target, expected):
    assert str(convert(Decimal(amount), source, target, fx)) == expected


def test_convert_unknown_currency(fx):
    with pytest.raises(FxError, match="no exchange rate for KWD"):
        convert(Decimal("1"), "USD", "KWD", fx)


@pytest.mark.parametrize("text", ["{", '{"base": "USD"}', '{"as_of": "2026-09-30", "base": "USD", "rates": {"USD": "2"}}'])
def test_load_rates_rejects_bad_files(tmp_path, text):
    path = tmp_path / "rates.json"
    path.write_text(text)
    with pytest.raises(FxError):
        load_rates(path)
