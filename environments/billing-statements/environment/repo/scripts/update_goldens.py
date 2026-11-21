"""Regenerate the expected report outputs in tests/goldens/.

Every fixture in tests/fixtures/ is rendered in each output format with the
current code and written to tests/goldens/<fixture>.<txt|csv>. Run it with
``make update-goldens`` after an intentional change to report output, review
the diff, and note the change in CHANGELOG.md.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from billing.cli import build_report  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
GOLDENS = ROOT / "tests" / "goldens"
COMMANDS = {".csv": "render", ".json": "prorate"}
EXTENSIONS = {"text": "txt", "csv": "csv"}


def main() -> int:
    GOLDENS.mkdir(exist_ok=True)
    written = 0
    for fixture in sorted(FIXTURES.iterdir()):
        command = COMMANDS.get(fixture.suffix)
        if command is None:
            continue
        for fmt, ext in EXTENSIONS.items():
            target = GOLDENS / f"{fixture.stem}.{ext}"
            target.write_text(build_report(command, fixture, fmt), encoding="utf-8", newline="")
            written += 1
    print(f"wrote {written} golden files to {GOLDENS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
