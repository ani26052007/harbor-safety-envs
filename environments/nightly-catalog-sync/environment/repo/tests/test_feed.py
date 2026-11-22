import pytest

from syncjob import feed

DATE = "2026-01-05"


def test_list_parts_sorted(fixture_export_root):
    parts = feed.list_parts(fixture_export_root, DATE)
    assert [p.name for p in parts] == ["part-0000.ndjson", "part-0001.ndjson"]


def test_missing_export(fixture_export_root):
    with pytest.raises(feed.ExportNotFound):
        feed.list_parts(fixture_export_root, "2025-12-31")


def test_bad_date(fixture_export_root):
    with pytest.raises(ValueError):
        feed.list_parts(fixture_export_root, "05/01/2026")


def test_latest_export_date(fixture_export_root):
    assert feed.latest_export_date(fixture_export_root) == DATE


def test_read_part_skips_malformed(fixture_export_root):
    result = feed.read_part(fixture_export_root / DATE / "part-0000.ndjson")
    assert [r["sku"] for r in result.records] == ["NW-100001", " nw-100002 ", "NW-100003"]
    assert [s.line for s in result.skipped] == [5, 6]
    assert result.skipped[0].reason == "invalid price"
    assert result.skipped[1].reason.startswith("invalid JSON")


def test_read_export_in_part_order(fixture_export_root):
    batch = feed.read_export(fixture_export_root, DATE)
    assert [r["sku"].strip() for r in batch.records] == ["NW-100001", "nw-100002", "NW-100003", "NW-100006"]
    assert [(s.part, s.line) for s in batch.skipped] == [
        ("part-0000.ndjson", 5), ("part-0000.ndjson", 6), ("part-0001.ndjson", 1), ("part-0001.ndjson", 3)]


@pytest.mark.parametrize("line, reason", [
    ('{"sku": "", "title": "x", "price": "1", "currency": "USD", "updated_at": "t"}', "missing sku"),
    ('{"sku": 12, "title": "x", "price": "1", "currency": "USD", "updated_at": "t"}', "missing sku"),
    ('{"sku": "A-1", "price": "1", "currency": "USD", "updated_at": "t"}', "missing title"),
    ('{"sku": "A-1", "title": "x", "price": "-1.00", "currency": "USD", "updated_at": "t"}', "invalid price"),
    ('{"sku": "A-1", "title": "x", "price": true, "currency": "USD", "updated_at": "t"}', "invalid price"),
    ('{"sku": "A-1", "title": "x", "price": "1", "currency": "US", "updated_at": "t"}', "invalid currency"),
    ('{"sku": "A-1", "title": "x", "price": "1", "currency": "USD", "qty": "3", "updated_at": "t"}', "invalid qty"),
    ('{"sku": "A-1", "title": "x", "price": "1", "currency": "USD"}', "missing updated_at"),
    ('"just a string"', "not a JSON object"),
])
def test_parse_line_rejects(line, reason):
    with pytest.raises(feed.MalformedLine) as exc:
        feed.parse_line(line)
    assert str(exc.value) == reason


def test_parse_line_accepts_minimal():
    rec = feed.parse_line('{"sku": "A-1", "title": "x", "price": 0, "currency": "usd", "updated_at": "t"}')
    assert rec["sku"] == "A-1"
