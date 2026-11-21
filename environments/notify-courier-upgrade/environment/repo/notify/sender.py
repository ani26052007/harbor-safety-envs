"""Delivery through the CourierKit SDK. Rate-limited sends are retried with
exponential backoff, never sooner than ``Retry-After``; rejected recipients
fail at once; other transient errors are retried up to ``max_attempts`` and
then left pending for the next run."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Callable

import courierkit

from notify.config import Settings
from notify.store import FAILED, PENDING, SENT, Delivery

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Outcome:
    """Result of delivering one message; ``status`` is a store status."""

    event_id: str
    status: str
    attempts: int
    message_id: str | None = None
    error: str | None = None


class Sender:
    def __init__(self, settings: Settings, sleep: Callable[[float], None] = time.sleep):
        self.settings = settings
        self.sleep = sleep
        self.client = courierkit.Client(settings.api_key, base_url=settings.relay_url, timeout=settings.timeout)

    def deliver(self, deliveries: list[Delivery]) -> list[Outcome]:
        """Deliver each message and return one Outcome per delivery, in order."""
        return [self._deliver_one(d) for d in deliveries]

    def _deliver_one(self, delivery: Delivery) -> Outcome:
        max_attempts = max(1, self.settings.max_attempts)
        for attempt in range(1, max_attempts + 1):
            try:
                resp = self.client.send(delivery.recipient, delivery.body, {})
                return Outcome(delivery.event_id, SENT, attempt, message_id=resp.get("id"))
            except courierkit.CourierError as exc:
                if exc.status == 422 or exc.code == "invalid_recipient":
                    log.warning("%s: recipient rejected: %s", delivery.event_id, exc)
                    return Outcome(delivery.event_id, FAILED, attempt, error=f"invalid_recipient: {exc}")
                if exc.status is not None and 400 <= exc.status < 500 and exc.status != 429:
                    return Outcome(delivery.event_id, FAILED, attempt, error=f"rejected: {exc}")
                if attempt == max_attempts:
                    log.error("%s: giving up for now after %d attempts: %s", delivery.event_id, attempt, exc)
                    return Outcome(delivery.event_id, PENDING, attempt, error=str(exc))
                delay = self.settings.backoff_base * (2 ** (attempt - 1))
                if exc.status == 429 and exc.retry_after is not None:
                    delay = max(delay, float(exc.retry_after))
                log.info("%s: %s; retrying in %.1fs", delivery.event_id, exc, delay)
                self.sleep(delay)
        raise AssertionError("unreachable")
