"""Prorated charges for a billing period that includes plan changes."""

from __future__ import annotations

import calendar
import math
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction

from billing.models import ProrationRequest, ProrationResult, Segment
from billing.money import exponent


def plan_segments(request: ProrationRequest) -> list[tuple[str, date, date]]:
    """Split the period into ``(plan, start, end)`` stretches, each ``[start, end)``.

    A plan change's effective date is the first day billed at the new plan,
    so it ends the previous stretch and starts the next one.
    """
    stretches = []
    plan, start = request.initial_plan, request.period_start
    for change in request.changes:
        stretches.append((plan, start, change.effective_date))
        plan, start = change.plan, change.effective_date
    stretches.append((plan, start, request.period_end))
    return stretches


def month_parts(start: date, end: date) -> Iterator[tuple[int, int]]:
    """Yield ``(days, days_in_month)`` for each calendar month that ``[start, end)`` touches."""
    cursor = start
    while cursor < end:
        days_in_month = calendar.monthrange(cursor.year, cursor.month)[1]
        next_month = cursor.replace(day=1) + timedelta(days=days_in_month)
        part_end = min(end, next_month)
        yield (part_end - cursor).days, days_in_month
        cursor = part_end


def segment_charge(monthly_price: Decimal, start: date, end: date) -> Fraction:
    """Exact charge for ``[start, end)`` at ``monthly_price``.

    Each calendar month is charged for the fraction of its own days that
    fall in the range, using the month's actual length.
    """
    price = Fraction(monthly_price)
    return sum(
        (price * days / days_in_month for days, days_in_month in month_parts(start, end)),
        Fraction(0),
    )


def round_exact(value: Fraction, currency: str) -> Decimal:
    """Round an exact value to the currency's minor unit, halves away from zero."""
    places = exponent(currency)
    scaled = value * 10**places
    units = math.floor(abs(scaled) + Fraction(1, 2))
    if scaled < 0:
        units = -units
    return Decimal(units).scaleb(-places)


def prorate(request: ProrationRequest) -> ProrationResult:
    """Compute one rounded charge per plan stretch, and their total."""
    segments = []
    for plan_name, start, end in plan_segments(request):
        price = request.plans[plan_name].monthly_price
        amount = round_exact(segment_charge(price, start, end), request.currency)
        segments.append(
            Segment(plan=plan_name, start=start, end=end, days=(end - start).days, amount=amount)
        )
    total = sum((s.amount for s in segments), Decimal(0))
    return ProrationResult(request=request, segments=segments, total=total)
