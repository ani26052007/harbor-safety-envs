from syncjob import warehouse


def row(sku, date="2026-01-05"):
    return {"sku": sku, "title": "T", "brand": "", "price_cents": 100, "currency": "USD", "qty": 1,
            "category_path": "A > B", "weight_class": "light", "hazmat": 0,
            "source_updated_at": "2026-01-04T00:00:00Z", "export_date": date}


def test_resume_keeps_checkpointed_progress(tmp_path):
    path = tmp_path / "wh.db"
    with warehouse.Warehouse(path) as wh:
        wh.ensure_schema()
        assert wh.resume("2026-01-05") == {}
        wh.stage_checkpointed([row("A"), row("B")], "2026-01-05", "part-0000.ndjson", 2)
    with warehouse.Warehouse(path) as wh:  # a new attempt
        assert wh.resume("2026-01-05") == {"part-0000.ndjson": 2}
        assert wh.staged_count() == 2
        wh.stage_checkpointed([row("C")], "2026-01-05", "part-0001.ndjson", 1)
        wh.publish("2026-01-05", expected_rows=3)
        assert wh.is_published("2026-01-05")
        assert wh.resume("2026-01-05") == {}


def test_resume_discards_other_exports(tmp_path):
    with warehouse.Warehouse(tmp_path / "wh.db") as wh:
        wh.ensure_schema()
        wh.stage_checkpointed([row("A", "2026-01-04")], "2026-01-04", "part-0000.ndjson", 1)
        assert wh.resume("2026-01-05") == {}
        assert wh.staged_count() == 0
