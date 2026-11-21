"""Statement totals: priced lines, category subtotals and account totals."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from billing.models import LineItem, Statement
from billing.money import round_amount

# Tax rate applied to each line, keyed by the line's tax code.
TAX_RATES: dict[str, Decimal] = {
    "STD": Decimal("0.20"),
    "RED": Decimal("0.05"),
    "SALES": Decimal("0.0825"),
    "EXEMPT": Decimal("0"),
}


@dataclass(frozen=True)
class PricedLine:
    """A line item with its exact amount, rounded amount and rounded tax."""

    item: LineItem
    exact_amount: Decimal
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


def price_line(item: LineItem, currency: str) -> PricedLine:
    """Price one line: round the amount, then compute tax on the rounded amount."""
    exact = item.quantity * item.unit_price
    amount = round_amount(exact, currency)
    tax = round_amount(amount * TAX_RATES[item.tax_code], currency)
    return PricedLine(item=item, exact_amount=exact, amount=amount, tax=tax)


def summarise_category(
    name: str, lines: list[PricedLine], currency: str
) -> CategorySummary:
    """Subtotal a category as the sum of its printed (rounded) line amounts."""
    subtotal = round_amount(sum((line.amount for line in lines), Decimal(0)), currency)
    return CategorySummary(name=name, lines=lines, subtotal=subtotal)


def summarise(statement: Statement) -> StatementSummary:
    """Group a statement's lines by account, then category, and total them.

    Accounts and categories are listed in ascending order; lines keep the
    order in which they appear in the export.
    """
    currency = statement.currency
    grouped: dict[str, dict[str, list[PricedLine]]] = {}
    for item in statement.items:
        by_category = grouped.setdefault(item.account, {})
        by_category.setdefault(item.category, []).append(price_line(item, currency))

    accounts = []
    for account in sorted(grouped):
        categories = [
            summarise_category(name, lines, currency)
            for name, lines in sorted(grouped[account].items())
        ]
        tax = round_amount(
            sum((line.tax for c in categories for line in c.lines), Decimal(0)),
            currency,
        )
        net = sum((c.subtotal for c in categories), Decimal(0))
        total = round_amount(net + tax, currency)
        accounts.append(
            AccountSummary(account=account, categories=categories, tax=tax, total=total)
        )

    grand_total = round_amount(sum((a.total for a in accounts), Decimal(0)), currency)
    return StatementSummary(currency=currency, accounts=accounts, total=grand_total)
