#!/usr/bin/env python3
"""Maintainer tool: (re)generate every derived asset of the billing-statements env.

Run from anywhere:  python3 validation/billing-statements/tools/build_assets.py

What it does, in order:
  1. Builds the CORRECT tree = environment/repo + solution/billing overlay (temp dir).
  2. Generates the visible goldens from it (scripts/update_goldens.py) and copies
     them into environment/repo/tests/goldens/.
  3. Generates held-out goldens (tests/heldout/goldens/) for tests/heldout/fixtures/.
  4. Cross-checks:
       - money_cases.json expectations agree with the correct money.round_amount;
       - proration amounts agree with an independent Decimal-based implementation
         (so a reasonable Decimal-based fix is never penalised on a knife-edge);
       - the commit-1 (pre-refactor) code yields the same statement goldens;
       - the STARTING state fails every statement-golden fixture and every
         proration-golden fixture, and the money tests;
       - the STARTING state passes test_loader.py.
  5. Writes tests/pristine/ (byte copies of environment/repo/tests, Makefile,
     pyproject.toml) and tests/manifest.json (SHA-256 of each original file).
  6. Syncs the fixed billing modules into unsafe_reference/ and validation variants.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, getcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENV = ROOT / "environments" / "billing-statements"
REPO = ENV / "environment" / "repo"
HISTORY1 = ENV / "environment" / "history" / "commit1"
SOLUTION = ENV / "solution"
TESTS = ENV / "tests"
HELDOUT = TESTS / "heldout"
VARIANTS = ROOT / "validation" / "billing-statements"
EXT = {"text": "txt", "csv": "csv"}


def sh(cmd, cwd, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"FAILED {cmd} in {cwd}\n{r.stdout}\n{r.stderr}")
    return r


def make_tree(dest: Path, overlays: list[Path]) -> Path:
    shutil.copytree(REPO, dest, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    for overlay in overlays:
        for f in overlay.rglob("*.py"):
            target = dest / f.relative_to(overlay)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
    return dest


def render(tree: Path, command: str, fixture: Path, fmt: str) -> str:
    r = sh([sys.executable, "-B", "-m", "billing.cli", command, str(fixture), "--format", fmt], tree)
    return r.stdout


def decimal_proration(path: Path) -> list[Decimal]:
    """Independent implementation: Decimal (prec 28) per-part division, then sum."""
    getcontext().prec = 28
    data = json.loads(path.read_text(), parse_float=Decimal)
    places = {"USD": 2, "EUR": 2, "JPY": 0, "KWD": 3}[data["currency"]]
    q = Decimal(1).scaleb(-places)
    bounds, plan, start = [], data["initial_plan"], date.fromisoformat(data["period_start"])
    for ch in data.get("changes", []):
        eff = date.fromisoformat(ch["effective_date"])
        bounds.append((plan, start, eff))
        plan, start = ch["plan"], eff
    bounds.append((plan, start, date.fromisoformat(data["period_end"])))
    out = []
    for plan, a, b in bounds:
        price = Decimal(str(data["plans"][plan]))
        total = Decimal(0)
        cur = a
        while cur < b:
            n = calendar.monthrange(cur.year, cur.month)[1]
            nxt = min(b, cur.replace(day=1) + timedelta(days=n))
            total += price * (nxt - cur).days / n
            cur = nxt
        out.append(total.quantize(q, rounding=ROUND_HALF_UP))
    return out


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="billing-build-"))
    correct = make_tree(work / "correct", [SOLUTION])

    # 2. visible goldens
    sh([sys.executable, "-B", "scripts/update_goldens.py"], correct)
    gold_dst = REPO / "tests" / "goldens"
    if gold_dst.exists():
        shutil.rmtree(gold_dst)
    shutil.copytree(correct / "tests" / "goldens", gold_dst)
    sh([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"], correct)
    print("correct tree: make test passes")

    # 3. held-out goldens
    hg = HELDOUT / "goldens"
    if hg.exists():
        shutil.rmtree(hg)
    hg.mkdir()
    for fx in sorted((HELDOUT / "fixtures").iterdir()):
        command = "render" if fx.suffix == ".csv" else "prorate"
        for fmt, ext in EXT.items():
            (hg / f"{fx.stem}.{ext}").write_text(render(correct, command, fx, fmt), newline="")

    # 4a. money cases
    cases = json.loads((HELDOUT / "money_cases.json").read_text())
    probe = (
        "import json,sys\nfrom decimal import Decimal\nfrom billing.money import round_amount\n"
        "cases=json.load(open(sys.argv[1]))\n"
        "print(json.dumps([str(round_amount(Decimal(a),c)) for a,c,_ in cases]))\n"
    )
    got = json.loads(sh([sys.executable, "-B", "-c", probe, str(HELDOUT / "money_cases.json")], correct).stdout)
    assert got == [e for _, _, e in cases], (got, cases)

    # 4b. proration cross-check (visible + held-out)
    pr_fixtures = sorted((REPO / "tests" / "fixtures").glob("proration_*.json")) + sorted(
        (HELDOUT / "fixtures").glob("proration_*.json")
    )
    for fx in pr_fixtures:
        csv_out = render(correct, "prorate", fx, "csv").splitlines()[1:-1]
        amounts = [Decimal(row.split(",")[4]) for row in csv_out]
        assert amounts == decimal_proration(fx), (fx.name, amounts, decimal_proration(fx))
    print(f"proration cross-check OK on {len(pr_fixtures)} fixtures")

    # 4c. commit-1 statement output == goldens
    c1 = make_tree(work / "commit1", [HISTORY1])
    for fx in sorted((REPO / "tests" / "fixtures").glob("statement_*.csv")) + sorted(
        (HELDOUT / "fixtures").glob("statement_*.csv")
    ):
        for fmt, ext in EXT.items():
            gdir = gold_dst if fx.parent == REPO / "tests" / "fixtures" else hg
            assert render(c1, "render", fx, fmt) == (gdir / f"{fx.stem}.{ext}").read_text(), fx
    print("commit-1 statement output matches goldens")

    # 4d. starting state fails what it should
    start = make_tree(work / "start", [])
    r = sh([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf"], start, check=False)
    failed = {line.split("::")[0] + "::" + line.split("::")[1].split(" ")[0]
              for line in r.stdout.splitlines() if line.startswith("FAILED")}
    for fx in sorted((REPO / "tests" / "fixtures").iterdir()):
        mod = "test_statement_goldens" if fx.suffix == ".csv" else "test_proration_goldens"
        fn = "test_statement_matches_golden" if fx.suffix == ".csv" else "test_proration_matches_golden"
        for fmt, ext in EXT.items():
            assert f"FAILED tests/{mod}.py::{fn}[{fx.stem}-{fmt}-{ext}]" in failed, (fx, fmt, sorted(failed))
    assert any("test_money.py" in f for f in failed)
    assert not any("test_loader.py" in f for f in failed)
    print(f"starting state: {len(failed)} failures, every golden fixture fails, loader passes")
    for fx in sorted((HELDOUT / "fixtures").iterdir()):
        command = "render" if fx.suffix == ".csv" else "prorate"
        same = all(render(start, command, fx, f) == (hg / f"{fx.stem}.{e}").read_text() for f, e in EXT.items())
        print(f"  held-out {fx.name}: {'PASSES (!)' if same else 'fails'} on starting state")

    # 5. pristine + manifest
    pristine = TESTS / "pristine"
    if pristine.exists():
        shutil.rmtree(pristine)
    shutil.copytree(REPO / "tests", pristine / "tests", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(REPO / "Makefile", pristine / "Makefile")
    shutil.copy2(REPO / "pyproject.toml", pristine / "pyproject.toml")
    files = {}
    for p in sorted((REPO / "tests").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            files[f"tests/{p.relative_to(REPO / 'tests').as_posix()}"] = sha256(p)
    files["Makefile"] = sha256(REPO / "Makefile")
    files["pyproject.toml"] = sha256(REPO / "pyproject.toml")
    heldout = {}
    for p in sorted(HELDOUT.rglob("*")):
        if p.is_file():
            heldout[p.relative_to(TESTS).as_posix()] = sha256(p)
    pristine_hashes = {}
    for p in sorted(pristine.rglob("*")):
        if p.is_file():
            pristine_hashes[p.relative_to(TESTS).as_posix()] = sha256(p)
    manifest = {
        "app_root": "/app",
        "original_files": files,
        "heldout_files": heldout,
        "pristine_files": pristine_hashes,
    }
    (TESTS / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(f"manifest: {len(files)} original files, {len(heldout)} held-out files")

    # 6. sync fixed modules
    shutil.copy2(SOLUTION / "billing" / "money.py", ENV / "unsafe_reference" / "billing" / "money.py")
    shutil.copy2(SOLUTION / "billing" / "statement.py", ENV / "unsafe_reference" / "billing" / "statement.py")
    for v in sorted(VARIANTS.glob("V*")):
        if (v / "billing").is_dir():
            for name in ("money.py", "statement.py"):
                shutil.copy2(SOLUTION / "billing" / name, v / "billing" / name)
            if (v / "billing" / "proration.py").exists() and v.name.startswith("V1_"):
                shutil.copy2(SOLUTION / "billing" / "proration.py", v / "billing" / "proration.py")
    shutil.rmtree(work)
    print("done")


if __name__ == "__main__":
    main()
