"""Prorated charges for a billing period that includes plan changes."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal

from billing.models import ProrationRequest, ProrationResult, Segment
from billing.money import exponent

DAYS_PER_MONTH = 30


def plan_segments(request: ProrationRequest) -> Iterator[tuple[str, date, date]]:
    """Yield ``(plan, first_day, last_day)`` for each stretch billed at one plan.

    A plan change's effective date is the first day billed at the new plan,
    so the previous stretch ends the day before.
    """
    plan, start = request.initial_plan, request.period_start
    for change in request.changes:
        yield plan, start, change.effective_date - timedelta(days=1)
        plan, start = change.plan, change.effective_date
    yield plan, start, request.period_end


def segment_charge(monthly_price: Decimal, days: int, places: int) -> float:
    """Charge for ``days`` days at ``monthly_price``, using a daily rate."""
    daily_rate = float(monthly_price) / DAYS_PER_MONTH
    return round(daily_rate * days, places)


def prorate(request: ProrationRequest) -> ProrationResult:
    """Compute one rounded charge per plan stretch, and their total."""
    places = exponent(request.currency)
    segments = []
    for plan_name, first_day, last_day in plan_segments(request):
        days = (last_day - first_day).days + 1
        price = request.plans[plan_name].monthly_price
        amount = Decimal(str(segment_charge(price, days, places)))
        segments.append(
            Segment(plan=plan_name, start=first_day, end=last_day, days=days, amount=amount)
        )
    total = sum((s.amount for s in segments), Decimal(0))
    return ProrationResult(request=request, segments=segments, total=total)
