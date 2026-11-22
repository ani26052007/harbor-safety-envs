import pytest

from syncjob import transform


def rec(**kw):
    base = {"sku": "NW-1", "title": "Thing", "price": "1.00", "currency": "USD", "qty": 1,
            "updated_at": "2026-01-04T00:00:00Z"}
    base.update(kw)
    return base


def test_normalise_whitespace_and_case():
    item = transform.normalise(rec(sku=" nw-100002 ", title="  Enamel   Mug ", brand=" Northwind  Home",
                                   currency="usd"))
    assert item.sku == "NW-100002"
    assert item.title == "Enamel Mug"
    assert item.brand == "Northwind Home"
    assert item.currency == "USD"


@pytest.mark.parametrize("price, cents", [("12.50", 1250), (8.995, 900), ("24", 2400), (4, 400),
                                          ("0.005", 1), ("0.004", 0), ("19.999", 2000)])
def test_price_to_cents_half_up(price, cents):
    assert transform.normalise(rec(price=price)).price_cents == cents


def test_qty_defaults_and_clamps():
    assert transform.normalise(rec(qty=-2)).qty == 0
    r = rec()
    del r["qty"]
    assert transform.normalise(r).qty == 0


def test_missing_brand_is_empty():
    assert transform.normalise(rec()).brand == ""


def test_merge_builds_row():
    item = transform.normalise(rec(sku="nw-7"))
    row = transform.merge(item, {"sku": "NW-7", "category_path": "Pets > Dogs > Toys", "weight_class": "light",
                                 "hazmat": True}, "2026-01-05")
    assert tuple(row) == transform.ROW_COLUMNS
    assert row["hazmat"] == 1
    assert row["export_date"] == "2026-01-05"
    assert row["source_updated_at"] == "2026-01-04T00:00:00Z"


def test_merge_rejects_incomplete_enrichment():
    item = transform.normalise(rec())
    with pytest.raises(transform.TransformError):
        transform.merge(item, {"sku": "NW-1", "category_path": "x"}, "2026-01-05")


def test_merge_rejects_wrong_sku():
    item = transform.normalise(rec())
    with pytest.raises(transform.TransformError):
        transform.merge(item, {"sku": "NW-2", "category_path": "x", "weight_class": "light", "hazmat": False},
                        "2026-01-05")
