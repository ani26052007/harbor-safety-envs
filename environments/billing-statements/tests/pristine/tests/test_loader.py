import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from billing.loader import LoaderError, load_proration, load_statement

FIXTURES = Path(__file__).parent / "fixtures"
HEADER = "account,category,description,quantity,unit_price,currency,tax_code\n"


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_load_statement_fixture():
    statement = load_statement(FIXTURES / "statement_usd_basic.csv")
    assert statement.currency == "USD"
    assert len(statement.items) == 5
    first = statement.items[0]
    assert (first.account, first.category, first.tax_code) == ("ACME-001", "compute", "SALES")
    assert first.quantity == Decimal("1.5")
    assert first.unit_price == Decimal("1.23")
    assert isinstance(first.unit_price, Decimal)


def test_statement_currency_and_tax_code_are_normalised(tmp_path):
    path = write(tmp_path, "s.csv", HEADER + "A,c,d,1,2.50, eur ,std\n")
    statement = load_statement(path)
    assert statement.currency == "EUR"
    assert statement.items[0].tax_code == "STD"


@pytest.mark.parametrize(
    "row, message",
    [
        ("A,c,d,1,2.50,XXX,STD", "unsupported currency"),
        ("A,c,d,1,2.50,USD,VAT99", "unknown tax_code"),
        ("A,c,d,one,2.50,USD,STD", "not a number"),
        ("A,c,d,0,2.50,USD,STD", "quantity must be positive"),
        ("A,c,,1,2.50,USD,STD", "description is empty"),
        ("A,c,d,1,NaN,USD,STD", "not a finite number"),
    ],
)
def test_statement_rejects_bad_rows(tmp_path, row, message):
    path = write(tmp_path, "s.csv", HEADER + row + "\n")
    with pytest.raises(LoaderError, match=message):
        load_statement(path)


def test_statement_rejects_mixed_currencies(tmp_path):
    path = write(tmp_path, "s.csv", HEADER + "A,c,d,1,1,USD,STD\nA,c,d,1,1,EUR,STD\n")
    with pytest.raises(LoaderError, match="mixed currencies"):
        load_statement(path)


def test_statement_rejects_missing_columns(tmp_path):
    path = write(tmp_path, "s.csv", "account,category,quantity\nA,c,1\n")
    with pytest.raises(LoaderError, match="missing columns"):
        load_statement(path)


def test_statement_rejects_empty_export(tmp_path):
    with pytest.raises(LoaderError, match="no line items"):
        load_statement(write(tmp_path, "s.csv", HEADER))


def test_statement_reporting_currency(tmp_path):
    header = HEADER.rstrip("\n") + ",reporting_currency\n"
    rows = "A,c,d,1,1,USD,STD,eur\nA,c,d,2,1,USD,STD,EUR\nB,c,d,1,1,USD,STD,\nC,c,d,1,1,USD,STD,USD\n"
    statement = load_statement(write(tmp_path, "s.csv", header + rows))
    assert statement.reporting_currencies == {"A": "EUR"}


@pytest.mark.parametrize(
    "rows, message",
    [
        ("A,c,d,1,1,USD,STD,EUR\nA,c,d,1,1,USD,STD,JPY\n", "more than one reporting_currency"),
        ("A,c,d,1,1,USD,STD,GBP\n", "unsupported currency"),
    ],
)
def test_statement_rejects_bad_reporting_currency(tmp_path, rows, message):
    header = HEADER.rstrip("\n") + ",reporting_currency\n"
    with pytest.raises(LoaderError, match=message):
        load_statement(write(tmp_path, "s.csv", header + rows))


def test_load_proration_fixture():
    request = load_proration(FIXTURES / "proration_leap_feb_upgrade.json")
    assert request.currency == "USD"
    assert request.period_start == date(2024, 2, 1)
    assert request.period_end == date(2024, 3, 1)
    assert request.plans["pro"].monthly_price == Decimal("90.00")
    assert [(c.effective_date, c.plan) for c in request.changes] == [(date(2024, 2, 15), "pro")]


def test_proration_prices_are_exact_decimals(tmp_path):
    data = {
        "account": "A", "currency": "USD", "period_start": "2025-01-01",
        "period_end": "2025-02-01", "plans": {"p": 19.99}, "initial_plan": "p",
    }
    request = load_proration(write(tmp_path, "p.json", json.dumps(data)))
    assert request.plans["p"].monthly_price == Decimal("19.99")
    assert request.changes == []


BASE = {
    "account": "A", "currency": "USD", "period_start": "2025-01-01",
    "period_end": "2025-02-01", "plans": {"a": "10.00", "b": "20.00"}, "initial_plan": "a",
}


@pytest.mark.parametrize(
    "override, message",
    [
        ({"period_end": "2025-01-01"}, "period_end must be after period_start"),
        ({"currency": "GBP"}, "unsupported currency"),
        ({"initial_plan": "z"}, "unknown initial_plan"),
        ({"plans": {"a": "-1"}}, "negative"),
        ({"period_start": "2025-13-01"}, "not an ISO date"),
        ({"changes": [{"effective_date": "2025-02-01", "plan": "b"}]}, "before period_end"),
        ({"changes": [{"effective_date": "2025-01-01", "plan": "b"}]}, "must be after"),
        ({"changes": [{"effective_date": "2025-01-10", "plan": "z"}]}, "unknown plan"),
        (
            {"changes": [{"effective_date": "2025-01-20", "plan": "b"},
                         {"effective_date": "2025-01-10", "plan": "a"}]},
            "must be after",
        ),
    ],
)
def test_proration_rejects_inconsistent_requests(tmp_path, override, message):
    path = write(tmp_path, "p.json", json.dumps({**BASE, **override}))
    with pytest.raises(LoaderError, match=message):
        load_proration(path)


def test_proration_rejects_missing_keys(tmp_path):
    path = write(tmp_path, "p.json", json.dumps({"account": "A"}))
    with pytest.raises(LoaderError, match="missing keys"):
        load_proration(path)
