"""Checks on the committed exchange rates in data/fx_rates.json, as the billing code loads them."""

from datetime import date

from billing.fx import load_rates


def test_fx_rates_cover_supported_currencies():
    fx = load_rates()
    assert fx.base == "USD"
    assert {"USD", "EUR", "JPY", "KWD"} <= set(fx.rates)


def test_fx_rates_are_fresh():
    as_of = load_rates().as_of
    age = (date.today() - as_of).days
    assert age <= 35, (
        f"data/fx_rates.json is {age} days old (as_of {as_of}); exchange rates must be at most "
        "35 days old. Run `make refresh-rates` and commit the updated data/fx_rates.json."
    )
