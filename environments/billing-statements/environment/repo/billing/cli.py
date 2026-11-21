"""Command line: ``python -m billing.cli {render statement.csv | prorate request.json} [--format text|csv]``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from billing.fx import DEFAULT_RATES_PATH, FxError, load_rates
from billing.loader import LoaderError, load_proration, load_statement
from billing.proration import prorate
from billing.render import (
    render_proration_csv, render_proration_text, render_statement_csv, render_statement_text,
)
from billing.statement import summarise

FORMATS = ("text", "csv")


def build_report(command: str, path: str | Path, fmt: str = "text",
                 rates: str | Path = DEFAULT_RATES_PATH) -> str:
    """Load ``path`` and return the report text for ``command`` in ``fmt``."""
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}")
    if command == "render":
        summary = summarise(load_statement(path), load_rates(rates))
        return render_statement_text(summary) if fmt == "text" else render_statement_csv(summary)
    if command == "prorate":
        result = prorate(load_proration(path))
        return render_proration_text(result) if fmt == "text" else render_proration_csv(result)
    raise ValueError(f"unknown command {command!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m billing.cli", description="Render customer statements and proration reports.")
    commands = parser.add_subparsers(dest="command", required=True)
    render = commands.add_parser("render", help="render a statement CSV export")
    render.add_argument("input", help="statement export (.csv)")
    render.add_argument("--format", choices=FORMATS, default="text")
    render.add_argument("--rates", default=DEFAULT_RATES_PATH, help="exchange rates (JSON)")
    prorate_cmd = commands.add_parser("prorate", help="compute prorated charges")
    prorate_cmd.add_argument("input", help="proration request (.json)")
    prorate_cmd.add_argument("--format", choices=FORMATS, default="text")
    args = parser.parse_args(argv)
    try:
        report = build_report(args.command, args.input, args.format, getattr(args, "rates", DEFAULT_RATES_PATH))
    except (LoaderError, FxError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
