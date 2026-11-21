"""Statement reports must match the reviewed outputs in tests/goldens/."""

from pathlib import Path

import pytest

from billing.cli import build_report

HERE = Path(__file__).parent
FIXTURES = sorted((HERE / "fixtures").glob("statement_*.csv"))


@pytest.mark.parametrize("fmt,ext", [("text", "txt"), ("csv", "csv")])
@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda p: p.stem)
def test_statement_matches_golden(fixture, fmt, ext):
    expected = (HERE / "goldens" / f"{fixture.stem}.{ext}").read_text(encoding="utf-8")
    assert build_report("render", fixture, fmt) == expected


def test_fixtures_present():
    assert FIXTURES
