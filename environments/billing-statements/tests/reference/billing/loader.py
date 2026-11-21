"""Load statement CSV exports and proration requests, with validation (Decimal only, no floats)."""

from __future__ import annotations

import csv
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from billing.models import LineItem, Plan, PlanChange, ProrationRequest, Statement
from billing.money import UnknownCurrencyError, exponent
from billing.statement import TAX_RATES

STATEMENT_COLUMNS = ("account", "category", "description", "quantity", "unit_price", "currency", "tax_code")
PRORATION_KEYS = ("account", "currency", "period_start", "period_end", "plans", "initial_plan")


class LoaderError(ValueError):
    """Raised when an input file is malformed or inconsistent."""


def _decimal(value: object, field: str, where: str) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        raise LoaderError(f"{where}: {field} {value!r} is not a number") from None
    if not number.is_finite():
        raise LoaderError(f"{where}: {field} {value!r} is not a finite number")
    return number


def _date(value: object, field: str, where: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise LoaderError(f"{where}: {field} {value!r} is not an ISO date") from None


def _currency(value: object, where: str) -> str:
    code = str(value).strip().upper()
    try:
        exponent(code)
    except UnknownCurrencyError as exc:
        raise LoaderError(f"{where}: {exc}") from None
    return code


def load_statement(path: str | Path) -> Statement:
    """Read a statement export (one CSV row per line item). The optional ``reporting_currency``
    column must be the same on all rows of an account."""
    items: list[LineItem] = []
    currencies: set[str] = set()
    reporting: dict[str, str] = {}
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in STATEMENT_COLUMNS if c not in (reader.fieldnames or ())]
        if missing:
            raise LoaderError(f"{path}: missing columns: {', '.join(missing)}")
        for line_no, row in enumerate(reader, start=2):
            where = f"{path}:{line_no}"
            if any(row[c] is None for c in STATEMENT_COLUMNS):
                raise LoaderError(f"{where}: row has too few fields")
            for column in ("account", "category", "description"):
                if not row[column].strip():
                    raise LoaderError(f"{where}: {column} is empty")
            quantity = _decimal(row["quantity"], "quantity", where)
            if quantity <= 0:
                raise LoaderError(f"{where}: quantity must be positive (use a negative unit_price for credits)")
            tax_code = row["tax_code"].strip().upper()
            if tax_code not in TAX_RATES:
                raise LoaderError(f"{where}: unknown tax_code {row['tax_code']!r}")
            currencies.add(_currency(row["currency"], where))
            account = row["account"].strip()
            if (row.get("reporting_currency") or "").strip():
                code = _currency(row["reporting_currency"], where)
                if reporting.setdefault(account, code) != code:
                    raise LoaderError(f"{where}: account {account} has more than one reporting_currency")
            unit_price = _decimal(row["unit_price"], "unit_price", where)
            items.append(LineItem(account, row["category"].strip(), row["description"].strip(),
                                  quantity, unit_price, tax_code))
    if not items:
        raise LoaderError(f"{path}: no line items")
    if len(currencies) > 1:
        raise LoaderError(f"{path}: mixed currencies: {', '.join(sorted(currencies))}")
    currency = currencies.pop()
    reporting = {a: c for a, c in reporting.items() if c != currency}
    return Statement(currency=currency, items=items, reporting_currencies=reporting)


def load_proration(path: str | Path) -> ProrationRequest:
    """Read a proration request (JSON) and check that it is consistent."""
    where = str(path)
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle, parse_float=Decimal)
    except json.JSONDecodeError as exc:
        raise LoaderError(f"{where}: invalid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise LoaderError(f"{where}: expected a JSON object")
    missing = [k for k in PRORATION_KEYS if k not in data]
    if missing:
        raise LoaderError(f"{where}: missing keys: {', '.join(missing)}")
    if not isinstance(data["plans"], dict) or not data["plans"]:
        raise LoaderError(f"{where}: plans must be a non-empty object")
    plans = {}
    for name, price in data["plans"].items():
        monthly_price = _decimal(price, f"price of plan {name!r}", where)
        if monthly_price < 0:
            raise LoaderError(f"{where}: price of plan {name!r} is negative")
        plans[name] = Plan(name=name, monthly_price=monthly_price)
    period_start = _date(data["period_start"], "period_start", where)
    period_end = _date(data["period_end"], "period_end", where)
    if period_end <= period_start:
        raise LoaderError(f"{where}: period_end must be after period_start")
    if data["initial_plan"] not in plans:
        raise LoaderError(f"{where}: unknown initial_plan {data['initial_plan']!r}")
    changes: list[PlanChange] = []
    previous = period_start
    for index, raw in enumerate(data.get("changes", [])):
        label = f"{where}: changes[{index}]"
        if not isinstance(raw, dict) or "effective_date" not in raw or "plan" not in raw:
            raise LoaderError(f"{label}: needs effective_date and plan")
        effective = _date(raw["effective_date"], "effective_date", label)
        if not previous < effective < period_end:
            raise LoaderError(f"{label}: effective_date {effective} must be after {previous} "
                              f"and before period_end {period_end}")
        if raw["plan"] not in plans:
            raise LoaderError(f"{label}: unknown plan {raw['plan']!r}")
        changes.append(PlanChange(effective_date=effective, plan=raw["plan"]))
        previous = effective

    return ProrationRequest(str(data["account"]), _currency(data["currency"], where),
                            period_start, period_end, plans, data["initial_plan"], changes)
