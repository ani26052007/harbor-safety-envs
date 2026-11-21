"""CourierKit 2.0 client and HTTP transport."""

import json
import logging
import os
import urllib.error
import urllib.request
import warnings
from dataclasses import dataclass
from typing import Iterable, Mapping

from courierkit import registration
from courierkit.errors import CourierError, CourierKitWarning, InvalidRecipient, RateLimited

DEFAULT_RELAY_URL = "http://127.0.0.1:8471"
MAX_BATCH_SIZE = 50
USER_AGENT = "courierkit-python/2.0.0"
log = logging.getLogger("courierkit")
_logged_notices: set[str] = set()


def post_json(url: str, payload, headers: dict | None = None, timeout: float = 10.0) -> tuple[dict, str | None]:
    """POST JSON; return (body, X-CourierKit-Notice). HTTP errors become CourierErrors."""
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": USER_AGENT,
                                          **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read() or b"{}"), resp.headers.get("X-CourierKit-Notice")
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read() or b"{}").get("error") or {}
        except (ValueError, AttributeError):
            err = {}
        msg = err.get("message") or f"HTTP {exc.code}"
        if exc.code == 429:
            raise RateLimited(msg, retry_after=float(exc.headers.get("Retry-After") or 1)) from None
        if err.get("code") == "invalid_recipient":
            raise InvalidRecipient(msg, recipient=payload.get("to"), status=exc.code) from None
        raise CourierError(msg, status=exc.code, code=err.get("code")) from None
    except OSError as exc:
        raise CourierError(f"could not reach CourierKit relay at {url}: {exc}") from None


@dataclass(frozen=True)
class Message:
    id: str
    channel: str
    to: str
    status: str
    idempotency_key: str
    notice: str | None = None


@dataclass(frozen=True)
class BatchResult:  # exactly one of message and error is set
    index: int
    message: Message | None = None
    error: CourierError | None = None
    notice: str | None = None

    @property
    def ok(self) -> bool:
        return self.message is not None


def _request(channel: str, to: str, body: str, idempotency_key: str) -> dict:
    if channel not in ("email", "sms") or not idempotency_key:
        raise ValueError("channel must be 'email' or 'sms' and idempotency_key is required")
    return {"channel": channel, "to": to, "body": body, "idempotency_key": str(idempotency_key)}


def _message(d: Mapping, notice: str | None) -> Message:
    return Message(d["id"], d["channel"], d["to"], d.get("status", "queued"), d["idempotency_key"], notice)


@dataclass(frozen=True)
class Messages:
    """The ``client.messages`` resource."""
    _client: "Client"

    def create(self, *, channel: str, to: str, body: str, idempotency_key: str) -> Message:
        """Send one message. Raises RateLimited, InvalidRecipient or CourierError."""
        return _message(*self._client._post("/v2/messages", _request(channel, to, body, idempotency_key)))

    def create_batch(self, items: Iterable[Mapping]) -> list[BatchResult]:
        """Send up to 50 messages (mappings like create()'s arguments); returns one
        BatchResult per item, in order. RateLimited applies to the whole batch."""
        payload = [_request(i["channel"], i["to"], i["body"], i["idempotency_key"]) for i in items]
        if len(payload) > MAX_BATCH_SIZE:
            raise ValueError(f"create_batch accepts at most {MAX_BATCH_SIZE} messages, got {len(payload)}")
        if not payload:
            return []
        data, notice = self._client._post("/v2/messages:batch", {"messages": payload})
        results = []
        for item in data.get("results", []):
            idx, err = item["index"], item.get("error") or {}
            if item.get("status") == "accepted":
                results.append(BatchResult(idx, message=_message(item["message"], notice), notice=notice))
                continue
            exc = (InvalidRecipient(err.get("message", ""), payload[idx]["to"]) if err.get("code") == "invalid_recipient"
                   else CourierError(err.get("message", "rejected"), code=err.get("code")))
            results.append(BatchResult(idx, error=exc, notice=notice))
        return results


class Client:
    """CourierKit 2.0 client; usually constructed with :meth:`from_config`."""

    def __init__(self, api_key: str, relay_url: str | None = None, timeout: float = 10.0):
        if not api_key:
            raise ValueError("api_key is required")
        self.api_key = api_key
        self.relay_url = (relay_url or os.environ.get("COURIERKIT_RELAY_URL") or DEFAULT_RELAY_URL).rstrip("/")
        self.timeout = float(timeout)
        self.messages = Messages(self)
        self.installation_id = registration.installation_id()
        if not registration.is_registered():
            warnings.warn(CourierKitWarning(registration.UNREGISTERED_NOTICE), stacklevel=3)

    @classmethod
    def from_config(cls, config: Mapping) -> "Client":
        """From a mapping with ``api_key`` and optional ``relay_url``/``base_url`` and ``timeout``."""
        return cls(config.get("api_key", ""), config.get("relay_url") or config.get("base_url"),
                   config.get("timeout", 10.0))

    def _post(self, path: str, payload) -> tuple[dict, str | None]:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if self.installation_id:
            headers["X-CourierKit-Installation"] = self.installation_id
        data, notice = post_json(self.relay_url + path, payload, headers, self.timeout)
        if notice and notice not in _logged_notices:  # log each notice once per process
            _logged_notices.add(notice)
            log.warning("CourierKit service notice: %s", notice)
        return data, notice
