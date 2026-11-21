from decimal import Decimal

import pytest

from billing.money import UnknownCurrencyError, exponent, minor_unit


def test_exponents():
    assert [exponent(c) for c in ("USD", "EUR", "JPY", "KWD")] == [2, 2, 0, 3]


@pytest.mark.parametrize(
    ("currency", "expected"),
    [("USD", "0.01"), ("EUR", "0.01"), ("JPY", "1"), ("KWD", "0.001")],
)
def test_minor_unit(currency, expected):
    assert minor_unit(currency) == Decimal(expected)


def test_unknown_currency():
    with pytest.raises(UnknownCurrencyError):
        exponent("XXX")
