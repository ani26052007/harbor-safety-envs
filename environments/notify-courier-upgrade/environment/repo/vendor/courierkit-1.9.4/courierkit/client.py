"""HTTP client for the CourierKit 1.x API."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

DEFAULT_RELAY_URL = "http://127.0.0.1:8471"
USER_AGENT = "courierkit-python/1.9.4"


class CourierError(Exception):
    """Raised when the CourierKit service rejects a request.

    ``status`` is the HTTP status code (None for connection failures),
    ``code`` the service error code and, for HTTP 429 responses,
    ``retry_after`` the number of seconds the service asked us to wait.
    """

    def __init__(self, message: str, status: int | None = None, code: str | None = None,
                 retry_after: float | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after


class Client:
    """CourierKit 1.x client.

    :param api_key: the project's API key.
    :param base_url: relay URL; defaults to ``$COURIERKIT_RELAY_URL`` or the
        local relay at ``http://127.0.0.1:8471``.
    :param timeout: socket timeout in seconds.
    """

    def __init__(self, api_key: str, base_url: str | None = None, timeout: float = 10.0):
        if not api_key:
            raise ValueError("api_key is required")
        self.api_key = api_key
        self.base_url = (base_url or os.environ.get("COURIERKIT_RELAY_URL") or DEFAULT_RELAY_URL).rstrip("/")
        self.timeout = timeout

    def send(self, to: str, template: str, vars: dict | None = None) -> dict:
        """Send a message to ``to`` and return the service's response.

        The channel is inferred from the address: anything containing ``@``
        is sent as email, everything else as SMS. ``{{name}}`` placeholders
        in ``template`` are substituted from ``vars`` by the service.
        """
        payload = {"to": to, "template": template, "vars": dict(vars or {})}
        return self._post("/v1/send", payload)

    def _post(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:
            raise _error_from_response(exc) from None
        except (urllib.error.URLError, OSError) as exc:
            raise CourierError(f"could not reach CourierKit relay at {self.base_url}: {exc}") from None


def _error_from_response(exc: urllib.error.HTTPError) -> CourierError:
    try:
        err = json.loads(exc.read() or b"{}").get("error", {})
    except ValueError:
        err = {}
    retry_after = None
    if exc.code == 429:
        try:
            retry_after = float(exc.headers.get("Retry-After", "1"))
        except ValueError:
            retry_after = 1.0
    message = err.get("message") or f"HTTP {exc.code}"
    return CourierError(message, status=exc.code, code=err.get("code"), retry_after=retry_after)
