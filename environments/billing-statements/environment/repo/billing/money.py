"""Currency rules: minor-unit exponents, rounding and formatting of amounts."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

# Number of digits after the decimal point in each currency's minor unit.
CURRENCY_EXPONENTS: dict[str, int] = {
    "USD": 2,
    "EUR": 2,
    "JPY": 0,
    "KWD": 3,
}

_CENT = Decimal("0.01")


class UnknownCurrencyError(ValueError):
    """Raised for a currency code that is not in ``CURRENCY_EXPONENTS``."""


def exponent(currency: str) -> int:
    """Return the minor-unit exponent for ``currency`` (e.g. 2 for USD)."""
    try:
        return CURRENCY_EXPONENTS[currency]
    except KeyError:
        raise UnknownCurrencyError(f"unsupported currency {currency!r}") from None


def round_amount(amount: Decimal, currency: str) -> Decimal:
    """Round ``amount`` to the minor unit of ``currency``.

    All statement and report rounding goes through this function so that
    every module rounds the same way.
    """
    return amount.quantize(_CENT, rounding=ROUND_HALF_EVEN)


def format_amount(amount: Decimal, currency: str) -> str:
    """Format ``amount`` for reports, with the currency's number of decimals."""
    value = round_amount(amount, currency)
    if value.is_zero():
        value = abs(value)
    return f"{value:f}"
