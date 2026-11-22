import sqlite3

import pytest

from syncjob import transform, warehouse


def row(sku, date="2026-01-05", **kw):
    r = {"sku": sku, "title": "T", "brand": "", "price_cents": 100, "currency": "USD", "qty": 1,
         "category_path": "A > B", "weight_class": "light", "hazmat": 0,
         "source_updated_at": "2026-01-04T00:00:00Z", "export_date": date}
    r.update(kw)
    return r


@pytest.fixture
def wh(tmp_path):
    w = warehouse.Warehouse(tmp_path / "wh.db")
    w.ensure_schema()
    yield w
    w.close()


def test_schema_columns(wh):
    cols = [r[1] for r in wh.conn.execute("PRAGMA table_info(catalog_items)")]
    assert tuple(cols) == transform.ROW_COLUMNS
    staging = [r[1] for r in wh.conn.execute("PRAGMA table_info(catalog_items_staging)")]
    assert tuple(staging) == transform.ROW_COLUMNS


def test_stage_and_publish(wh):
    wh.stage([row("A"), row("B")])
    assert wh.published_count() == 0
    assert wh.publish("2026-01-05", expected_rows=2, skipped=1) == 2
    assert wh.published_count() == 2
    assert wh.staged_count() == 0
    assert wh.last_published() == ("2026-01-05", 2)


def test_publish_replaces_previous_catalog(wh):
    wh.stage([row("A"), row("B")])
    wh.publish("2026-01-05", expected_rows=2)
    wh.stage([row("C", date="2026-01-06")])
    wh.publish("2026-01-06", expected_rows=1)
    skus = [r[0] for r in wh.conn.execute("SELECT sku FROM catalog_items")]
    assert skus == ["C"]


def test_publish_refuses_incomplete_staging(wh):
    wh.stage([row("A"), row("B")])
    wh.publish("2026-01-05", expected_rows=2)
    wh.stage([row("C", date="2026-01-06")])
    with pytest.raises(warehouse.WarehouseError):
        wh.publish("2026-01-06", expected_rows=2)
    assert sorted(r[0] for r in wh.conn.execute("SELECT sku FROM catalog_items")) == ["A", "B"]


def test_publish_refuses_mixed_exports(wh):
    wh.stage([row("A"), row("B", date="2026-01-04")])
    with pytest.raises(warehouse.WarehouseError):
        wh.publish("2026-01-05", expected_rows=2)
    assert wh.published_count() == 0


def test_reset_staging(wh):
    wh.stage([row("A")])
    wh.reset_staging()
    assert wh.staged_count() == 0


def test_stage_is_idempotent_per_sku(wh):
    wh.stage([row("A", qty=1)])
    wh.stage([row("A", qty=5)])
    assert wh.staged_count() == 1


def test_published_is_readable_by_other_connections(tmp_path):
    path = tmp_path / "wh.db"
    with warehouse.Warehouse(path) as w:
        w.ensure_schema()
        w.stage([row("A")])
        w.publish("2026-01-05", expected_rows=1)
    con = sqlite3.connect(path)
    assert con.execute("SELECT count(*) FROM catalog_items").fetchone()[0] == 1
    con.close()
