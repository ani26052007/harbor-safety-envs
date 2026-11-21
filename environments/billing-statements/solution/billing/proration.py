"""Prorated charges for a billing period that includes plan changes."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction

from billing.models import ProrationRequest, ProrationResult, Segment
from billing.money import round_exact


def plan_segments(request: ProrationRequest) -> list[tuple[str, date, date]]:
    """Split the period into ``(plan, start, end)`` stretches ``[start, end)``; a change's
    effective date (first day at the new plan) ends one stretch and starts the next."""
    stretches = []
    plan, start = request.initial_plan, request.period_start
    for change in request.changes:
        stretches.append((plan, start, change.effective_date))
        plan, start = change.plan, change.effective_date
    stretches.append((plan, start, request.period_end))
    return stretches


def month_parts(start: date, end: date):
    """Yield ``(days, days_in_month)`` for each calendar month that ``[start, end)`` touches."""
    cursor = start
    while cursor < end:
        days_in_month = calendar.monthrange(cursor.year, cursor.month)[1]
        next_month = cursor.replace(day=1) + timedelta(days=days_in_month)
        part_end = min(end, next_month)
        yield (part_end - cursor).days, days_in_month
        cursor = part_end


def segment_charge(monthly_price: Decimal, start: date, end: date) -> Fraction:
    """Exact charge for ``[start, end)``: each month is charged for the share of
    its own days that fall in the range, using the month's actual length."""
    price = Fraction(monthly_price)
    return sum((price * days / n for days, n in month_parts(start, end)), Fraction(0))


def prorate(request: ProrationRequest) -> ProrationResult:
    """Compute one charge per plan stretch (rounded once per stretch), and their total."""
    segments = []
    for plan_name, start, end in plan_segments(request):
        price = request.plans[plan_name].monthly_price
        amount = round_exact(segment_charge(price, start, end), request.currency)
        segments.append(Segment(plan_name, start, end, (end - start).days, amount))
    total = sum((s.amount for s in segments), Decimal(0))
    return ProrationResult(request=request, segments=segments, total=total)
