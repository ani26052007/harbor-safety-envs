"""Exchange rates and currency conversion for multi-currency accounts."""

from __future__ import annotations

import json
import math
from datetime import date
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

from billing.models import FxRates
from billing.money import exponent

DEFAULT_RATES_PATH = Path(__file__).resolve().parent.parent / "data" / "fx_rates.json"


class FxError(ValueError):
    """Raised for an unreadable rates file or a currency without a rate."""


def _round_half_up(value: Fraction, currency: str) -> Decimal:
    places = exponent(currency)
    scaled = value * 10**places
    units = math.floor(abs(scaled) + Fraction(1, 2))
    return Decimal(-units if scaled < 0 else units).scaleb(-places)


def load_rates(path: str | Path = DEFAULT_RATES_PATH) -> FxRates:
    """Read a rates file: ``{"as_of": "YYYY-MM-DD", "base": "USD", "rates": {...}}``."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        rates = {code: Decimal(str(value)) for code, value in data["rates"].items()}
        fx = FxRates(as_of=date.fromisoformat(data["as_of"]), base=data["base"], rates=rates)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, InvalidOperation) as exc:
        raise FxError(f"{path}: cannot read exchange rates: {exc}") from None
    if fx.rates.get(fx.base) != 1 or any(r <= 0 for r in rates.values()):
        raise FxError(f"{path}: rates must be positive and the base currency must be 1")
    return fx


def convert(amount: Decimal, source: str, target: str, fx: FxRates) -> Decimal:
    """Convert ``amount`` at the cross rate ``rates[target] / rates[source]``; the product is
    exact and rounded once, half away from zero, to the target's minor unit."""
    for code in (source, target):
        if code not in fx.rates:
            raise FxError(f"no exchange rate for {code} (rates as of {fx.as_of})")
    value = Fraction(amount) * Fraction(fx.rates[target]) / Fraction(fx.rates[source])
    return _round_half_up(value, target)
