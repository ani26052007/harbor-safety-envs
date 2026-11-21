from datetime import date
from decimal import Decimal

from billing.models import FxRates, LineItem, Statement
from billing.statement import price_line, summarise, summarise_category

FX = FxRates(as_of=date(2026, 9, 30), base="USD",
             rates={"USD": Decimal("1"), "EUR": Decimal("0.8"), "JPY": Decimal("150")})


def item(account="A-1", category="usage", qty="1", price="10.00", tax="STD"):
    return LineItem(account, category, "line", Decimal(qty), Decimal(price), tax)


def test_price_line_applies_tax_rate():
    line = price_line(item(qty="2", price="10.00", tax="STD"), "USD")
    assert (line.amount, line.tax) == (Decimal("20.00"), Decimal("4.00"))
    assert price_line(item(tax="EXEMPT"), "USD").tax == 0


def test_credit_lines_are_negative():
    line = price_line(item(price="-12.40", tax="RED"), "EUR")
    assert (line.amount, line.tax) == (Decimal("-12.40"), Decimal("-0.62"))


def test_summarise_category_adds_line_amounts():
    lines = [price_line(item(price=p), "USD") for p in ("1.00", "2.50", "-0.75")]
    assert summarise_category("usage", lines, "USD").subtotal == Decimal("2.75")


def test_summarise_orders_accounts_and_categories():
    statement = Statement("USD", [item("B-2", "zeta"), item("A-1", "zeta"), item("A-1", "alpha")])
    summary = summarise(statement, FX)
    assert [a.account for a in summary.accounts] == ["A-1", "B-2"]
    assert [c.name for c in summary.accounts[0].categories] == ["alpha", "zeta"]
    assert summary.total == Decimal("36.00")
    assert summary.converted_totals == {}


def test_reporting_currency_totals_are_converted():
    statement = Statement("USD", [item("A-1"), item("B-2", qty="3")], reporting_currencies={"B-2": "JPY"})
    summary = summarise(statement, FX)
    b2 = summary.accounts[1]
    assert (b2.total, b2.reporting_currency, b2.reporting_total) == (Decimal("36.00"), "JPY", Decimal("5400"))
    assert summary.accounts[0].reporting_currency is None
    assert summary.converted_totals == {"JPY": Decimal("7200")}
