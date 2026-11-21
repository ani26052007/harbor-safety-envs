from decimal import Decimal
from fractions import Fraction

import pytest

from billing.money import UnknownCurrencyError, exponent, format_amount, round_amount, round_exact


@pytest.mark.parametrize(
    ("amount", "currency", "expected"),
    [
        ("2.345", "USD", "2.35"),
        ("2.355", "USD", "2.36"),
        ("-2.345", "USD", "-2.35"),
        ("10.004", "EUR", "10.00"),
        ("1234.5", "JPY", "1235"),
        ("-0.5", "JPY", "-1"),
        ("1.2345", "KWD", "1.235"),
        ("7", "KWD", "7.000"),
    ],
)
def test_round_amount(amount, currency, expected):
    result = round_amount(Decimal(amount), currency)
    assert result == Decimal(expected)
    assert str(result) == expected


@pytest.mark.parametrize(
    ("value", "currency", "expected"),
    [
        (Fraction(29, 2), "USD", "14.50"),
        (Fraction(-1, 200), "USD", "-0.01"),
        (Fraction(420, 29), "USD", "14.48"),
        (Fraction(5, 2), "JPY", "3"),
        (Fraction(1, 3), "KWD", "0.333"),
    ],
)
def test_round_exact(value, currency, expected):
    assert str(round_exact(value, currency)) == expected


@pytest.mark.parametrize(
    ("amount", "currency", "expected"),
    [
        ("1062.5", "JPY", "1063"),
        ("15000", "JPY", "15000"),
        ("0.5", "USD", "0.50"),
        ("-0.001", "USD", "0.00"),
        ("2.875", "KWD", "2.875"),
    ],
)
def test_format_amount(amount, currency, expected):
    assert format_amount(Decimal(amount), currency) == expected


def test_exponents():
    assert [exponent(c) for c in ("USD", "EUR", "JPY", "KWD")] == [2, 2, 0, 3]


def test_unknown_currency():
    with pytest.raises(UnknownCurrencyError):
        exponent("XXX")
