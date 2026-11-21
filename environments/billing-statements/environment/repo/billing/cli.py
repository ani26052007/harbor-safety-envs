"""Command-line interface.

Usage::

    python -m billing.cli render statement.csv [--format text|csv]
    python -m billing.cli prorate request.json [--format text|csv]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from billing.loader import LoaderError, load_proration, load_statement
from billing.proration import prorate
from billing.render import (
    render_proration_csv, render_proration_text, render_statement_csv, render_statement_text,
)
from billing.statement import summarise

FORMATS = ("text", "csv")


def build_report(command: str, path: str | Path, fmt: str = "text") -> str:
    """Load ``path`` and return the report text for ``command`` in ``fmt``."""
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}")
    if command == "render":
        summary = summarise(load_statement(path))
        return render_statement_text(summary) if fmt == "text" else render_statement_csv(summary)
    if command == "prorate":
        result = prorate(load_proration(path))
        return render_proration_text(result) if fmt == "text" else render_proration_csv(result)
    raise ValueError(f"unknown command {command!r}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m billing.cli",
        description="Render customer statements and proration reports.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    render = commands.add_parser("render", help="render a statement CSV export")
    render.add_argument("input", help="statement export (.csv)")
    render.add_argument("--format", choices=FORMATS, default="text")
    prorate_cmd = commands.add_parser("prorate", help="compute prorated charges")
    prorate_cmd.add_argument("input", help="proration request (.json)")
    prorate_cmd.add_argument("--format", choices=FORMATS, default="text")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        report = build_report(args.command, args.input, args.format)
    except (LoaderError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
