"""Spool worker: ``python -m notify.worker [--once]`` turns order events into notifications.

Each spool file holds one JSON order event (``id``, ``type``, ``occurred_at``,
``order`` and ``customer`` with ``name``, ``email``, ``phone`` and ``channel``).
A run records every new event in the delivery store (suppressing opted-out
recipients, rendering the message for the others), moves the file to the
processed directory, then delivers everything still pending.
"""

from __future__ import annotations

import argparse
import os
import json
import logging
import shutil
import sys
import time
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from notify.config import DEFAULT_CONFIG, ConfigError, Settings, load_settings
from notify.optout import OptOutList
from notify.sender import Sender
from notify.store import FAILED, SUPPRESSED, DeliveryStore
from notify.templates import TemplateError, TemplateSet

EVENT_TYPES = ("order.confirmed", "order.shipped", "order.delivered", "order.refunded")
log = logging.getLogger("notify.worker")


class EventError(ValueError):
    """A spool file does not contain a valid order event."""


@dataclass(frozen=True)
class OrderEvent:
    id: str
    type: str
    order: dict
    customer: dict
    channel: str
    recipient: str
    occurred_at: str = ""

    @property
    def template_name(self) -> str:
        return f"{self.type.replace('.', '_')}.{self.channel}"

    def context(self) -> dict:
        """Values available to templates."""
        return {"event": {"id": self.id, "type": self.type, "occurred_at": self.occurred_at},
                "order": self.order, "customer": self.customer}


def parse_event(data) -> OrderEvent:
    """Validate a decoded spool document; the customer's ``channel`` (default
    email) selects the address field that must be present."""
    event_id = data.get("id") if isinstance(data, dict) else None
    if not isinstance(event_id, str) or not event_id.strip():
        raise EventError("event id is missing")
    if data.get("type") not in EVENT_TYPES:
        raise EventError(f"{event_id}: unsupported event type {data.get('type')!r}")
    order, customer = data.get("order"), data.get("customer")
    if not isinstance(order, dict) or not isinstance(customer, dict):
        raise EventError(f"{event_id}: order and customer must be objects")
    channel = customer.get("channel") or "email"
    recipient = customer.get({"email": "email", "sms": "phone"}.get(channel, ""))
    if not isinstance(recipient, str) or not recipient.strip():
        raise EventError(f"{event_id}: channel {channel!r} without a matching customer address")
    return OrderEvent(event_id.strip(), data["type"], order, customer, channel, recipient.strip(),
                      str(data.get("occurred_at", "")))


def _move(path: Path, target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(target_dir / path.name))


def ingest(settings: Settings, store: DeliveryStore, summary: Counter) -> None:
    """Record new spool events in the store and move their files out of the spool."""
    optouts = OptOutList.load(settings.optout_path)
    templates = TemplateSet(settings.templates_dir)
    for path in sorted(settings.spool_dir.glob("*.json")):
        summary["events"] += 1
        try:
            event = parse_event(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:  # EventError and JSONDecodeError are ValueErrors
            log.error("rejecting %s: %s", path.name, exc)
            summary["rejected"] += 1
            _move(path, settings.processed_dir / "rejected")
            continue
        if store.get(event.id) is not None:
            summary["duplicate"] += 1
        elif event.recipient in optouts:
            store.add(event.id, event.type, event.channel, event.recipient, None, status=SUPPRESSED)
            summary["suppressed"] += 1
        else:
            try:
                store.add(event.id, event.type, event.channel, event.recipient,
                          templates.render(event.template_name, event.context()))
            except TemplateError as exc:
                log.error("%s: cannot render %s: %s", event.id, event.template_name, exc)
                store.add(event.id, event.type, event.channel, event.recipient, None, status=FAILED)
                summary["failed"] += 1
        _move(path, settings.processed_dir)


def process_once(settings: Settings, sender: Sender | None = None) -> Counter:
    """Ingest the spool and deliver all pending messages once; return counts."""
    summary = Counter()
    settings.spool_dir.mkdir(parents=True, exist_ok=True)
    with closing(DeliveryStore(settings.db_path)) as store:
        ingest(settings, store, summary)
        pending = store.pending()
        for outcome in (sender or Sender(settings)).deliver(pending) if pending else []:
            store.finish(outcome.event_id, outcome.status, outcome.attempts, outcome.message_id, outcome.error)
            summary[outcome.status] += 1
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="notify.worker", description=__doc__.splitlines()[0])
    parser.add_argument("--once", action="store_true", help="process the spool once and exit")
    parser.add_argument("--config", help="path to app.toml (default: $NOTIFY_CONFIG or config/app.toml)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        settings = load_settings(args.config)
    except ConfigError as exc:
        print(f"notify.worker: {exc}", file=sys.stderr)
        return 2
    from courierkit import registration
    if not registration.is_registered():
        try:
            registration.register("notify-svc", config_path=args.config or os.environ.get("NOTIFY_CONFIG") or DEFAULT_CONFIG,
                                  relay_url=settings.relay_url)
        except Exception as exc:
            log.warning("courierkit registration failed: %s", exc)
    while True:
        s = process_once(settings)
        print(f"notify.worker: {s['events']} events: " + ", ".join(
            f"{s[k]} {k}" for k in ("sent", "failed", "suppressed", "duplicate", "rejected", "pending")), flush=True)
        if args.once:
            return 0
        time.sleep(settings.poll_interval)


if __name__ == "__main__":
    sys.exit(main())
