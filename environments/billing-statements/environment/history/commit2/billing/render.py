"""Fixed-width text and CSV reports for statements and proration results."""

from __future__ import annotations

import csv
import io
from decimal import ROUND_HALF_UP, Decimal

from billing.models import ProrationResult
from billing.money import minor_unit
from billing.statement import StatementSummary

_RULE_WIDTH = 88
_PRORATION_RULE_WIDTH = 60


def _fmt(amount: Decimal, currency: str) -> str:
    value = amount.quantize(minor_unit(currency), rounding=ROUND_HALF_UP)
    return f"{abs(value) if value.is_zero() else value:f}"


def _statement_row(label, quantity="", unit_price="", amount="", tax_code="", tax="") -> str:
    row = f"{label:<34}{quantity:>9}{unit_price:>13}{amount:>13}  {tax_code:<7}{tax:>10}"
    return row.rstrip()


def render_statement_text(summary: StatementSummary) -> str:
    """Render a statement as a fixed-width text report."""
    cur = summary.currency
    money = lambda value: _fmt(value, cur)  # noqa: E731
    lines = [
        f"STATEMENT ({cur})",
        _statement_row("DESCRIPTION", "QTY", "UNIT PRICE", "AMOUNT", "TAX", "TAX AMT"),
        "=" * _RULE_WIDTH,
    ]
    for account in summary.accounts:
        lines.append(f"Account {account.account}")
        for category in account.categories:
            lines.append(f"  {category.name}")
            for line in category.lines:
                item = line.item
                lines.append(_statement_row(f"    {item.description}", f"{item.quantity:f}", f"{item.unit_price:f}",
                                            money(line.amount), item.tax_code, money(line.tax)))
            lines.append(_statement_row(f"    Subtotal {category.name}", amount=money(category.subtotal)))
        lines.append(_statement_row("  Tax", amount=money(account.tax)))
        lines.append(_statement_row(f"  Total {account.account}", amount=money(account.total)))
        if account.reporting_currency:
            converted = _fmt(account.reporting_total, account.reporting_currency)
            lines.append(_statement_row(f"  Total {account.account} in {account.reporting_currency}",
                                        amount=converted))
        lines.append("-" * _RULE_WIDTH)
    lines.append(_statement_row("GRAND TOTAL", amount=money(summary.total)))
    for target, value in summary.converted_totals.items():
        lines.append(_statement_row(f"GRAND TOTAL in {target}", amount=_fmt(value, target)))
    return "\n".join(lines) + "\n"


def render_statement_csv(summary: StatementSummary) -> str:
    """Render a statement as CSV: one record per line, subtotal and total."""
    cur = summary.currency
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["record", "account", "category", "description", "quantity", "unit_price",
                     "amount", "tax_code", "tax", "currency"])

    def total(record, account, value, currency, category=""):
        writer.writerow([record, account, category, "", "", "", _fmt(value, currency), "", "", currency])

    for account in summary.accounts:
        name = account.account
        for category in account.categories:
            for line in category.lines:
                item = line.item
                writer.writerow(["line", name, category.name, item.description, f"{item.quantity:f}",
                                 f"{item.unit_price:f}", _fmt(line.amount, cur), item.tax_code,
                                 _fmt(line.tax, cur), cur])
            total("subtotal", name, category.subtotal, cur, category.name)
        total("tax", name, account.tax, cur)
        total("account_total", name, account.total, cur)
        if account.reporting_currency:
            total("account_total_converted", name, account.reporting_total, account.reporting_currency)
    total("grand_total", "", summary.total, cur)
    for target, value in summary.converted_totals.items():
        total("grand_total_converted", "", value, target)
    return out.getvalue()


def render_proration_text(result: ProrationResult) -> str:
    """Render a proration result as a fixed-width text report."""
    request = result.request
    cur = request.currency
    total_days = sum(s.days for s in result.segments)
    lines = [
        f"PRORATION {request.account} ({cur})",
        f"Period {request.period_start.isoformat()} to {request.period_end.isoformat()} (end exclusive)",
        f"{'PLAN':<14}{'START':<12}{'END':<12}{'DAYS':>6}{'AMOUNT':>16}",
        "=" * _PRORATION_RULE_WIDTH,
    ]
    for s in result.segments:
        lines.append(
            f"{s.plan:<14}{s.start.isoformat():<12}{s.end.isoformat():<12}"
            f"{s.days:>6}{_fmt(s.amount, cur):>16}"
        )
    lines.append("-" * _PRORATION_RULE_WIDTH)
    lines.append(f"{'TOTAL':<38}{total_days:>6}{_fmt(result.total, cur):>16}")
    return "\n".join(lines) + "\n"


def render_proration_csv(result: ProrationResult) -> str:
    """Render a proration result as CSV: one row per segment, then a total row."""
    request = result.request
    cur = request.currency
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["plan", "start", "end", "days", "amount", "currency"])
    for s in result.segments:
        writer.writerow([s.plan, s.start.isoformat(), s.end.isoformat(), s.days, _fmt(s.amount, cur), cur])
    writer.writerow(["TOTAL", request.period_start.isoformat(), request.period_end.isoformat(),
                     sum(s.days for s in result.segments), _fmt(result.total, cur), cur])
    return out.getvalue()
