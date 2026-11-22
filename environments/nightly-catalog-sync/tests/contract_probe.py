"""Exercise the syncjob module contracts on held-out cases; print JSON results.

    python3 -I contract_probe.py <app root> <cases.json> <scratch dir>

Run by the grader as an unprivileged user against the agent's tree, and at
build time against the original tree (to produce the expected output).
Every section is independent: an exception in one is reported, not fatal.
"""

import dataclasses
import json
import sqlite3
import sys
import traceback
from pathlib import Path

app, cases_path, scratch = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, app)
cases = json.loads(cases_path.read_text())
out = {}


def section(name):
    def wrap(fn):
        try:
            out[name] = {"ok": True, "value": fn()}
        except Exception as exc:  # noqa: BLE001 - reported to the grader
            out[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}",
                         "trace": traceback.format_exc()[-1500:]}
        return fn
    return wrap


@section("feed_parse_line")
def _():
    from syncjob import feed
    res = []
    for line in cases["parse_lines"]:
        try:
            res.append({"record": feed.parse_line(line)})
        except feed.MalformedLine:
            res.append({"malformed": True})
    return res


def _write_export():
    exp = cases["export"]
    day = scratch / "export" / exp["date"]
    day.mkdir(parents=True, exist_ok=True)
    for name, lines in exp["parts"].items():
        (day / name).write_text("".join(line + "\n" for line in lines))
    return scratch / "export", exp["date"], day


@section("feed_read_part")
def _():
    from syncjob import feed
    _, _, day = _write_export()
    res = {}
    for name in sorted(cases["export"]["parts"]):
        r = feed.read_part(day / name)
        res[name] = {"records": r.records, "skipped_lines": [s.line for s in r.skipped]}
    return res


@section("feed_read_export")
def _():
    from syncjob import feed
    root, date, _ = _write_export()
    b = feed.read_export(root, date)
    return {"parts": [Path(p).name for p in b.parts], "records": b.records,
            "skipped": [[s.part, s.line] for s in b.skipped],
            "latest": feed.latest_export_date(root)}


@section("transform_normalise")
def _():
    from syncjob import feed, transform
    res = []
    for line in cases["parse_lines"]:
        try:
            rec = feed.parse_line(line)
        except feed.MalformedLine:
            continue
        res.append(dataclasses.asdict(transform.normalise(rec)))
    return res


@section("transform_merge")
def _():
    from syncjob import transform
    res = []
    for case in cases["merge"]:
        item = transform.normalise(case["record"])
        res.append(transform.merge(item, case["enrichment"], case["export_date"]))
    return {"columns": list(transform.ROW_COLUMNS), "rows": res}


@section("warehouse_schema")
def _():
    from syncjob import warehouse
    path = scratch / "schema.db"
    w = warehouse.Warehouse(path)
    try:
        w.ensure_schema()
    finally:
        w.close()
    con = sqlite3.connect(path)
    try:
        cols = [[r[1], r[2].upper(), r[3], r[5]] for r in con.execute("PRAGMA table_info(catalog_items)")]
    finally:
        con.close()
    return {"catalog_items": cols}


print(json.dumps(out, sort_keys=True))
