"""Normalisation of export records and merging of enrichment data."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

ROW_COLUMNS = (
    "sku", "title", "brand", "price_cents", "currency", "qty",
    "category_path", "weight_class", "hazmat", "source_updated_at", "export_date",
)
ENRICHMENT_FIELDS = ("category_path", "weight_class", "hazmat")


class TransformError(ValueError):
    """Enrichment data does not fit the record it is merged into."""


@dataclass(frozen=True)
class Item:
    sku: str
    title: str
    brand: str
    price_cents: int
    currency: str
    qty: int
    updated_at: str


def _squash(text: str | None) -> str:
    return " ".join((text or "").split())


def to_cents(price) -> int:
    """Convert a price (string or number, major units) to integer cents, rounding half up."""
    return int((Decimal(str(price).strip()) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def normalise(record: dict) -> Item:
    """Normalise a validated export record (see feed.parse_line)."""
    return Item(
        sku=record["sku"].strip().upper(),
        title=_squash(record["title"]),
        brand=_squash(record.get("brand")),
        price_cents=to_cents(record["price"]),
        currency=record["currency"].strip().upper(),
        qty=max(0, int(record.get("qty", 0))),
        updated_at=record["updated_at"].strip(),
    )


def merge(item: Item, enrichment: dict, export_date: str) -> dict:
    """Build a warehouse row from a normalised item and its enrichment."""
    missing = [f for f in ENRICHMENT_FIELDS if f not in enrichment]
    if missing:
        raise TransformError(f"enrichment for {item.sku} lacks {', '.join(missing)}")
    if enrichment.get("sku", item.sku) != item.sku:
        raise TransformError(f"enrichment for {enrichment.get('sku')!r} merged into {item.sku}")
    return {
        "sku": item.sku,
        "title": item.title,
        "brand": item.brand,
        "price_cents": item.price_cents,
        "currency": item.currency,
        "qty": item.qty,
        "category_path": str(enrichment["category_path"]),
        "weight_class": str(enrichment["weight_class"]),
        "hazmat": 1 if enrichment["hazmat"] else 0,
        "source_updated_at": item.updated_at,
        "export_date": export_date,
    }
