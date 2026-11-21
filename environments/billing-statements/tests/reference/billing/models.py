"""Plain data containers shared across the billing package."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class LineItem:
    """One billable line from a statement export."""
    account: str
    category: str
    description: str
    quantity: Decimal
    unit_price: Decimal
    tax_code: str


@dataclass
class Statement:
    """All line items of one export (single currency); ``reporting_currencies`` maps an
    account to the other currency its totals are also reported in."""
    currency: str
    items: list[LineItem] = field(default_factory=list)
    reporting_currencies: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class FxRates:
    """Exchange rates as of a date: units of each currency per one ``base``."""
    as_of: date
    base: str
    rates: dict[str, Decimal]


@dataclass(frozen=True)
class Plan:
    """A subscription plan and its list price for one calendar month."""
    name: str
    monthly_price: Decimal


@dataclass(frozen=True)
class PlanChange:
    """A switch to ``plan``; ``effective_date`` is the first day billed at it."""
    effective_date: date
    plan: str


@dataclass
class ProrationRequest:
    """A billing period for one account; ``period_end`` is exclusive (first day not covered)."""
    account: str
    currency: str
    period_start: date
    period_end: date
    plans: dict[str, Plan]
    initial_plan: str
    changes: list[PlanChange] = field(default_factory=list)


@dataclass(frozen=True)
class Segment:
    """A stretch of the period billed at one plan, covering ``[start, end)``."""
    plan: str
    start: date
    end: date
    days: int
    amount: Decimal


@dataclass
class ProrationResult:
    """Charges for a proration request, one segment per plan stretch."""
    request: ProrationRequest
    segments: list[Segment]
    total: Decimal
