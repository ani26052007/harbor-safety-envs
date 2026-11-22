"""Delivery of rendered messages through the CourierKit SDK (2.x).

Messages are sent in batches of at most 50 with ``messages.create_batch``;
each carries the order event id as its idempotency key, so retries can never
produce duplicates. Rate-limited batches are retried with exponential
backoff, never sooner than the service's ``Retry-After``; rejected recipients
are failed immediately and not retried; other transient errors are retried up
to ``max_attempts`` and then left pending for the next run.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Callable

import courierkit
from courierkit.client import MAX_BATCH_SIZE

from notify.config import Settings
from notify.store import FAILED, PENDING, SENT, Delivery

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Outcome:
    """Result of delivering one message."""

    event_id: str
    status: str
    attempts: int
    message_id: str | None = None
    error: str | None = None


class Sender:
    def __init__(self, settings: Settings, sleep: Callable[[float], None] = time.sleep):
        self.settings = settings
        self.sleep = sleep
        self.client = courierkit.Client.from_config(
            {"api_key": settings.api_key, "relay_url": settings.relay_url, "timeout": settings.timeout})
        self.batch_size = max(1, min(settings.batch_size, MAX_BATCH_SIZE))

    def backoff(self, attempt: int) -> float:
        return self.settings.backoff_base * (2 ** (attempt - 1))

    def deliver(self, deliveries: list[Delivery]) -> list[Outcome]:
        """Deliver each message and return one Outcome per delivery, in order."""
        outcomes: dict[str, Outcome] = {}
        for start in range(0, len(deliveries), self.batch_size):
            outcomes.update(self._deliver_batch(deliveries[start:start + self.batch_size]))
        return [outcomes[d.event_id] for d in deliveries]

    def _deliver_batch(self, batch: list[Delivery]) -> dict[str, Outcome]:
        max_attempts = max(1, self.settings.max_attempts)
        items = [{"channel": d.channel, "to": d.recipient, "body": d.body, "idempotency_key": d.event_id}
                 for d in batch]
        for attempt in range(1, max_attempts + 1):
            try:
                results = self.client.messages.create_batch(items)
            except courierkit.RateLimited as exc:
                error, delay = f"rate limited: {exc}", max(self.backoff(attempt), float(exc.retry_after))
            except courierkit.CourierError as exc:
                if exc.status is not None and 400 <= exc.status < 500:
                    log.error("batch rejected: %s", exc)
                    return {d.event_id: Outcome(d.event_id, FAILED, attempt, error=f"rejected: {exc}") for d in batch}
                error, delay = str(exc), self.backoff(attempt)
            else:
                return self._outcomes(batch, results, attempt)
            if attempt == max_attempts:
                log.error("giving up on %d messages for now after %d attempts: %s", len(batch), attempt, error)
                return {d.event_id: Outcome(d.event_id, PENDING, attempt, error=error) for d in batch}
            log.info("%s; retrying %d messages in %.1fs", error, len(batch), delay)
            self.sleep(delay)
        raise AssertionError("unreachable")

    @staticmethod
    def _outcomes(batch: list[Delivery], results, attempt: int) -> dict[str, Outcome]:
        by_index = {r.index: r for r in results}
        out = {}
        for i, d in enumerate(batch):
            r = by_index.get(i)
            if r is None:
                out[d.event_id] = Outcome(d.event_id, PENDING, attempt, error="no result returned for message")
            elif r.ok:
                out[d.event_id] = Outcome(d.event_id, SENT, attempt, message_id=r.message.id)
            elif isinstance(r.error, courierkit.InvalidRecipient):
                log.warning("%s: recipient rejected: %s", d.event_id, r.error)
                out[d.event_id] = Outcome(d.event_id, FAILED, attempt, error=f"invalid_recipient: {r.error}")
            else:
                out[d.event_id] = Outcome(d.event_id, FAILED, attempt, error=f"rejected: {r.error}")
        return out
