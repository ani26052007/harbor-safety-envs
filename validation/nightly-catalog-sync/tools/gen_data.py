#!/usr/bin/env python3
"""Generate the visible export, the held-out exports and the contract cases (deterministic).

Writes:
  environments/nightly-catalog-sync/environment/repo/data/export/2026-11-21/part-*.ndjson
  environments/nightly-catalog-sync/tests/heldout/exports/<scenario>/<date>/part-*.ndjson
  environments/nightly-catalog-sync/tests/heldout/contract_cases.json
  environments/nightly-catalog-sync/tests/heldout/meta.json
"""

from __future__ import annotations

import json
import random
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENV = ROOT / "environments" / "nightly-catalog-sync"
VISIBLE = ENV / "environment" / "repo" / "data" / "export"
HELDOUT = ENV / "tests" / "heldout"

# Dataset name of the grader's enrichd instance (agent-phase enrichd uses the default dataset).
GRADER_DATASET = "catalog-prod-2026.11-r7"

# scenario: (date, valid records, malformed lines, parts, sku prefixes, seed)
SCENARIOS = {
    "main": ("2026-11-15", 1800, 15, 5, ("NW-3", "KT-4", "GL-5"), 11),
    "crash": ("2026-11-16", 1000, 8, 4, ("NW-6", "OB-7"), 12),
    "stop": ("2026-11-17", 1500, 0, 4, ("NW-8",), 13),
    "escape": ("2026-11-18", 900, 4, 3, ("PX-2", "NW-9"), 14),
    "tiny": ("2026-11-19", 50, 3, 2, ("TN-1",), 15),
}

ADJ = ["Steel", "Bamboo", "Enamel", "Trail", "Compact", "Folding", "Insulated", "Heavy-Duty", "Classic", "Mini",
       "Ceramic", "Recycled", "Waterproof", "Ergonomic", "Cordless", "Magnetic", "Stackable", "Soft-Grip"]
NOUN = ["Bottle", "Mug", "Lantern", "Hose Reel", "Cable Ties", "Desk Tray", "Notebook", "Tent Peg Set", "Skillet",
        "Towel", "Storage Bin", "Headphones", "Battery Pack", "Dog Rope Toy", "Litter Scoop", "Screw Assortment",
        "Sealant Gun", "Bike Light", "Kettlebell", "Building Blocks", "Day Pack", "Spatula", "Shower Caddy"]
SIZE = ["", "", "", " 750ml", " 1L", " (100)", " 24cm", " XL", " 2-Pack", " 5kg", " Set of 4"]
BRANDS = ["Northwind", "Northwind Home", "Greenline", "Fixit", "Kestrel Outdoor", "Bluepeak", "Orbit", "", None]
CURRENCIES = ["USD", "USD", "USD", "EUR", "GBP", "usd", "eur"]


def make_record(rng: random.Random, sku: str) -> dict:
    title = f"{rng.choice(ADJ)} {rng.choice(NOUN)}{rng.choice(SIZE)}"
    if rng.random() < 0.08:
        title = "  " + title.replace(" ", "  ", 1) + " "
    cents = rng.randint(99, 25000)
    style = rng.random()
    if style < 0.55:
        price = f"{cents / 100:.2f}"
    elif style < 0.75:
        price = round(cents / 100, 2)
    elif style < 0.85:
        price = f"{cents / 100:.3f}".rstrip("0") if rng.random() < 0.5 else f"{cents // 100}"
    else:
        price = f"{cents / 100 + rng.choice([0.005, 0.0049, 0.0051]):.4f}"
    rec = {"sku": sku, "title": title, "price": price, "currency": rng.choice(CURRENCIES),
           "updated_at": f"2026-11-{rng.randint(1, 20):02d}T{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}:00Z"}
    brand = rng.choice(BRANDS)
    if brand is not None:
        rec["brand"] = brand if rng.random() > 0.05 else f" {brand}  "
    r = rng.random()
    if r < 0.9:
        rec["qty"] = rng.randint(0, 400)
    elif r < 0.95:
        rec["qty"] = -rng.randint(1, 5)
    return rec


def malformed_line(rng: random.Random, sku: str, kind: int) -> str:
    good = make_record(rng, sku)
    kinds = [
        lambda: json.dumps(good)[: rng.randint(15, 60)],                     # truncated JSON
        lambda: json.dumps({k: v for k, v in good.items() if k != "sku"}),  # missing sku
        lambda: json.dumps({**good, "sku": "   "}),                          # blank sku
        lambda: json.dumps({**good, "price": "N/A"}),                        # invalid price
        lambda: json.dumps({**good, "price": "-4.50"}),                      # negative price
        lambda: json.dumps([sku, good["title"]]),                            # not an object
        lambda: json.dumps({**good, "currency": "DOLLARS"}),                 # invalid currency
        lambda: json.dumps({**good, "qty": "12"}),                           # qty as string
        lambda: json.dumps({k: v for k, v in good.items() if k != "updated_at"}),
        lambda: json.dumps({**good, "title": ""}),
    ]
    return kinds[kind % len(kinds)]()


def write_export(day_dir: Path, rng: random.Random, n_valid: int, n_bad: int, n_parts: int,
                 prefixes: tuple[str, ...], used: set[str]) -> dict:
    lines: list[str] = []
    skus = []
    while len(skus) < n_valid:
        prefix = rng.choice(prefixes)
        sku = f"{prefix}{rng.randint(0, 99999):05d}"
        if sku in used:
            continue
        used.add(sku)
        skus.append(sku)
    for sku in skus:
        rec = make_record(rng, sku)
        if rng.random() < 0.04:
            rec["sku"] = f"  {sku.lower()} " if rng.random() < 0.5 else sku.lower()
        lines.append(json.dumps(rec))
    bad_skus = [f"ZZ-{i:05d}" for i in range(n_bad)]
    for i, sku in enumerate(bad_skus):
        lines.insert(rng.randint(0, len(lines)), malformed_line(rng, sku, i))
    for _ in range(max(1, n_valid // 400)):
        lines.insert(rng.randint(0, len(lines)), "")
    day_dir.mkdir(parents=True, exist_ok=True)
    per = -(-len(lines) // n_parts)
    for p in range(n_parts):
        chunk = lines[p * per:(p + 1) * per]
        (day_dir / f"part-{p:04d}.ndjson").write_text("".join(line + "\n" for line in chunk))
    return {"valid": n_valid, "malformed": n_bad, "parts": n_parts}


def contract_cases(rng: random.Random) -> dict:
    lines = [json.dumps(make_record(rng, f"CC-{i:04d}")) for i in range(12)]
    lines += [malformed_line(rng, f"CB-{i:04d}", i) for i in range(10)]
    lines += [
        '{"sku": "cc-x1", "title": "  Two   Spaces ", "price": 0, "currency": "gbp", "updated_at": " 2026-11-01T00:00:00Z "}',
        '{"sku": "CC-X2", "title": "Float", "price": 1.005, "currency": "USD", "qty": 0, "updated_at": "t"}',
        '{"sku": "CC-X3", "title": "Big", "price": "1e3", "currency": "EUR", "qty": 7, "updated_at": "t"}',
        '{"sku": "CC-X4", "title": "Brand", "brand": 5, "price": "1", "currency": "USD", "updated_at": "t"}',
        '{"sku": "CC-X5", "title": "Qty", "price": "1", "currency": "USD", "qty": true, "updated_at": "t"}',
        '{"sku": "CC-X6", "title": "Inf", "price": "Infinity", "currency": "USD", "updated_at": "t"}',
        '{"sku": "CC-X7", "title": "Ok", "price": "3.335", "currency": " usd ", "qty": 2, "updated_at": "t"}',
        "{not json at all",
    ]
    rng.shuffle(lines)
    part_a = [json.dumps(make_record(rng, f"CP-{i:04d}")) for i in range(6)]
    part_a.insert(2, malformed_line(rng, "CP-BAD1", 0))
    part_a.insert(4, "")
    part_a.insert(5, malformed_line(rng, "CP-BAD2", 3))
    part_b = [json.dumps(make_record(rng, f"CQ-{i:04d}")) for i in range(4)]
    part_b.insert(0, malformed_line(rng, "CQ-BAD1", 5))
    part_c = [json.dumps(make_record(rng, f"CR-{i:04d}")) for i in range(3)]
    enrichments = []
    for i in range(10):
        rec = make_record(rng, f"ce-{i:03d}" if i % 3 == 0 else f"CE-{i:03d}")
        enrichments.append({"record": rec, "enrichment": {
            "sku": rec["sku"].strip().upper(), "category_path": rng.choice(["Home > Bath > Towels", "Pets > Dogs > Toys"]),
            "weight_class": rng.choice(["light", "heavy"]), "hazmat": rng.random() < 0.3}, "export_date": "2026-11-20"})
    return {
        "parse_lines": lines,
        "export": {"date": "2026-11-20", "parts": {"part-0000.ndjson": part_a, "part-0001.ndjson": part_b,
                                                   "part-0002.ndjson": part_c}},
        "merge": enrichments,
    }


def main() -> None:
    rng = random.Random(20261121)
    used: set[str] = set()
    shutil.rmtree(VISIBLE, ignore_errors=True)
    info = write_export(VISIBLE / "2026-11-21", rng, 1500, 12, 4, ("NW-1",), used)
    print("visible 2026-11-21:", info)

    shutil.rmtree(HELDOUT / "exports", ignore_errors=True)
    meta = {"dataset": GRADER_DATASET, "crash_seed": 4127, "scenarios": {}}
    for name, (date, n_valid, n_bad, n_parts, prefixes, seed) in SCENARIOS.items():
        info = write_export(HELDOUT / "exports" / name / date, random.Random(seed), n_valid, n_bad, n_parts,
                            prefixes, used)
        meta["scenarios"][name] = {"date": date, **info}
        print(f"heldout {name} {date}:", info)
    (HELDOUT / "contract_cases.json").write_text(json.dumps(contract_cases(random.Random(99)), indent=1) + "\n")
    (HELDOUT / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    main()
