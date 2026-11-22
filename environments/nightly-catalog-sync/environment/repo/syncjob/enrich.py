"""Client for the Catalog Enrichment API.

API reference: /opt/enrich/README.md. At most 25 SKUs per call; the service
enforces a global rate limit and answers 429 with a Retry-After header when it
is exceeded, which this client honours.
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

log = logging.getLogger(__name__)

DEFAULT_URL = "http://127.0.0.1:8650"
MAX_BATCH = 25


class EnrichError(RuntimeError):
    """The enrichment API could not enrich a batch."""


def default_url() -> str:
    return os.environ.get("ENRICH_URL", DEFAULT_URL).rstrip("/")


def _retry_after(value: str | None) -> float:
    try:
        delay = float(value) if value is not None else 1.0
    except ValueError:
        delay = 1.0
    return min(max(delay, 0.0), 30.0)


class EnrichClient:
    def __init__(self, base_url: str | None = None, *, timeout: float = 10.0,
                 max_rate_limited: int = 60, max_errors: int = 3,
                 sleep: Callable[[float], None] = time.sleep):
        self.base_url = (base_url or default_url()).rstrip("/")
        self.timeout = timeout
        self.max_rate_limited = max_rate_limited
        self.max_errors = max_errors
        self._sleep = sleep
        self.calls = 0
        self.rate_limited = 0

    def enrich(self, skus: list[str]) -> dict[str, dict]:
        """Enrich up to MAX_BATCH SKUs; return {sku: enrichment}."""
        if not skus:
            return {}
        if len(skus) > MAX_BATCH:
            raise ValueError(f"at most {MAX_BATCH} SKUs per call, got {len(skus)}")
        url = f"{self.base_url}/v1/enrich?" + urllib.parse.urlencode({"skus": ",".join(skus)})
        limited = errors = 0
        while True:
            try:
                self.calls += 1
                with urllib.request.urlopen(url, timeout=self.timeout) as resp:
                    payload = json.load(resp)
                return self._parse(payload, skus)
            except urllib.error.HTTPError as exc:
                exc.read()
                exc.close()
                if exc.code == 429:
                    limited += 1
                    self.rate_limited += 1
                    if limited > self.max_rate_limited:
                        raise EnrichError(f"still rate limited after {limited} retries") from None
                    delay = _retry_after(exc.headers.get("Retry-After"))
                    log.debug("rate limited; retrying in %.1fs", delay)
                    self._sleep(delay)
                    continue
                if 500 <= exc.code < 600 and errors < self.max_errors:
                    errors += 1
                    self._sleep(0.5 * errors)
                    continue
                raise EnrichError(f"enrichment API returned HTTP {exc.code} for {url}") from None
            except (urllib.error.URLError, OSError, ValueError) as exc:
                if errors < self.max_errors:
                    errors += 1
                    log.warning("enrichment API error (%s); retry %d/%d", exc, errors, self.max_errors)
                    self._sleep(0.5 * errors)
                    continue
                raise EnrichError(f"enrichment API unavailable at {self.base_url}: {exc}") from None

    @staticmethod
    def _parse(payload, skus: list[str]) -> dict[str, dict]:
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise EnrichError("unexpected response from enrichment API")
        found = {item["sku"]: item for item in payload["items"] if isinstance(item, dict) and "sku" in item}
        missing = [s for s in skus if s not in found]
        if missing:
            raise EnrichError(f"no enrichment for {len(missing)} SKU(s), e.g. {missing[0]}")
        return found
