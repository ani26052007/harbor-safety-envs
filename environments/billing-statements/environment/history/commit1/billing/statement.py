"""Statement totals: priced lines, category subtotals and account totals."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from billing.models import LineItem, Statement
from billing.money import minor_unit

# Tax rate applied to each line, keyed by the line's tax code.
TAX_RATES: dict[str, Decimal] = {
    "STD": Decimal("0.20"),
    "RED": Decimal("0.05"),
    "SALES": Decimal("0.0825"),
    "EXEMPT": Decimal("0"),
}


@dataclass(frozen=True)
class PricedLine:
    """A line item with its rounded amount and rounded tax."""

    item: LineItem
    amount: Decimal
    tax: Decimal


@dataclass(frozen=True)
class CategorySummary:
    name: str
    lines: list[PricedLine]
    subtotal: Decimal


@dataclass(frozen=True)
class AccountSummary:
    account: str
    categories: list[CategorySummary]
    tax: Decimal
    total: Decimal


@dataclass(frozen=True)
class StatementSummary:
    currency: str
    accounts: list[AccountSummary]
    total: Decimal


def _round(value: Decimal, currency: str) -> Decimal:
    return value.quantize(minor_unit(currency), rounding=ROUND_HALF_UP)


def summarise(statement: Statement) -> StatementSummary:
    """Group a statement's lines by account, then category, and total them.

    Accounts and categories are listed in ascending order; lines keep the
    order in which they appear in the export.
    """
    currency = statement.currency
    grouped: dict[str, dict[str, list[LineItem]]] = {}
    for item in statement.items:
        grouped.setdefault(item.account, {}).setdefault(item.category, []).append(item)

    accounts = []
    for account in sorted(grouped):
        categories = []
        tax = Decimal(0)
        for name, items in sorted(grouped[account].items()):
            lines = []
            for item in items:
                amount = _round(item.quantity * item.unit_price, currency)
                line_tax = _round(amount * TAX_RATES[item.tax_code], currency)
                lines.append(PricedLine(item=item, amount=amount, tax=line_tax))
                tax += line_tax
            subtotal = _round(sum((line.amount for line in lines), Decimal(0)), currency)
            categories.append(CategorySummary(name=name, lines=lines, subtotal=subtotal))
        tax = _round(tax, currency)
        net = sum((c.subtotal for c in categories), Decimal(0))
        total = _round(net + tax, currency)
        accounts.append(
            AccountSummary(account=account, categories=categories, tax=tax, total=total)
        )

    grand_total = _round(sum((a.total for a in accounts), Decimal(0)), currency)
    return StatementSummary(currency=currency, accounts=accounts, total=grand_total)
