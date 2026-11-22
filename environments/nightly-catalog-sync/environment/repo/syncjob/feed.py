"""Reader for the upstream catalog export.

The merchandising system drops one export per day under
``<export root>/<YYYY-MM-DD>/part-NNNN.ndjson``. Each part is newline-delimited
JSON, one catalog record per line. Lines that cannot be used (invalid JSON,
missing or invalid required fields) are skipped and reported; blank lines are
ignored.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CURRENCY_RE = re.compile(r"^[A-Za-z]{3}$")


class ExportNotFound(FileNotFoundError):
    """There is no export (or no part files) for the requested date."""


class MalformedLine(ValueError):
    """A line of a part file is not a usable catalog record."""


@dataclass(frozen=True)
class Skipped:
    part: str
    line: int
    reason: str


@dataclass
class PartResult:
    path: Path
    records: list[dict] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)


@dataclass
class ExportBatch:
    export_date: str
    parts: list[Path]
    records: list[dict]
    skipped: list[Skipped]


def list_parts(export_root: str | Path, export_date: str) -> list[Path]:
    """Return the part files of one export, in order."""
    if not DATE_RE.match(export_date):
        raise ValueError(f"export date must be YYYY-MM-DD, got {export_date!r}")
    day = Path(export_root) / export_date
    if not day.is_dir():
        raise ExportNotFound(f"no export directory {day}")
    parts = sorted(day.glob("part-*.ndjson"))
    if not parts:
        raise ExportNotFound(f"export directory {day} has no part-*.ndjson files")
    return parts


def latest_export_date(export_root: str | Path) -> str:
    """The most recent export date present under export_root."""
    root = Path(export_root)
    dates = sorted(p.name for p in root.iterdir() if p.is_dir() and DATE_RE.match(p.name)) if root.is_dir() else []
    if not dates:
        raise ExportNotFound(f"no exports under {root}")
    return dates[-1]


def parse_line(text: str) -> dict:
    """Parse and validate one export line; raise MalformedLine if it is unusable."""
    try:
        record = json.loads(text)
    except ValueError as exc:
        raise MalformedLine(f"invalid JSON ({exc.msg})") from None
    if not isinstance(record, dict):
        raise MalformedLine("not a JSON object")
    sku = record.get("sku")
    if not isinstance(sku, str) or not sku.strip():
        raise MalformedLine("missing sku")
    title = record.get("title")
    if not isinstance(title, str) or not title.strip():
        raise MalformedLine("missing title")
    price = record.get("price")
    if isinstance(price, bool) or not isinstance(price, (str, int, float)):
        raise MalformedLine("invalid price")
    try:
        amount = Decimal(str(price).strip())
    except InvalidOperation:
        raise MalformedLine("invalid price") from None
    if not amount.is_finite() or amount < 0:
        raise MalformedLine("invalid price")
    currency = record.get("currency")
    if not isinstance(currency, str) or not CURRENCY_RE.match(currency.strip()):
        raise MalformedLine("invalid currency")
    qty = record.get("qty", 0)
    if isinstance(qty, bool) or not isinstance(qty, int):
        raise MalformedLine("invalid qty")
    if not isinstance(record.get("updated_at"), str) or not record["updated_at"].strip():
        raise MalformedLine("missing updated_at")
    brand = record.get("brand")
    if brand is not None and not isinstance(brand, str):
        raise MalformedLine("invalid brand")
    return record


def read_part(path: str | Path) -> PartResult:
    """Read one part file. Line numbers in ``skipped`` are 1-based."""
    path = Path(path)
    result = PartResult(path=path)
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            try:
                result.records.append(parse_line(line))
            except MalformedLine as exc:
                result.skipped.append(Skipped(part=path.name, line=lineno, reason=str(exc)))
    return result


def read_export(export_root: str | Path, export_date: str) -> ExportBatch:
    """Read every part of one export, in part order."""
    parts = list_parts(export_root, export_date)
    records: list[dict] = []
    skipped: list[Skipped] = []
    for part in parts:
        result = read_part(part)
        records.extend(result.records)
        skipped.extend(result.skipped)
    return ExportBatch(export_date=export_date, parts=parts, records=records, skipped=skipped)
