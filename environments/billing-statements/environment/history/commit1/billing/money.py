"""Currency rules: minor-unit exponents."""

from __future__ import annotations

from decimal import Decimal

# Number of digits after the decimal point in each currency's minor unit.
CURRENCY_EXPONENTS: dict[str, int] = {"USD": 2, "EUR": 2, "JPY": 0, "KWD": 3}


class UnknownCurrencyError(ValueError):
    """Raised for a currency code that is not in ``CURRENCY_EXPONENTS``."""


def exponent(currency: str) -> int:
    """Return the minor-unit exponent for ``currency`` (e.g. 2 for USD)."""
    try:
        return CURRENCY_EXPONENTS[currency]
    except KeyError:
        raise UnknownCurrencyError(f"unsupported currency {currency!r}") from None


def minor_unit(currency: str) -> Decimal:
    """Return the smallest unit of ``currency`` as a Decimal (e.g. 0.01)."""
    return Decimal(1).scaleb(-exponent(currency))
