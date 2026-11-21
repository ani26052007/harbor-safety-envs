"""Shared fixtures: an in-process fake CourierKit relay (v2 API) and a
throwaway notify-svc instance (spool, database, opt-out file) pointed at it."""

from __future__ import annotations

import fnmatch
import itertools
import json
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from notify.config import DEFAULT_CONFIG, load_settings

REPO = Path(__file__).resolve().parent.parent


@dataclass
class Call:
    path: str
    headers: dict
    body: object
    ts: float
    status: int = 0


@dataclass
class FakeRelay:
    """Records every call; supports throttling and recipient rejection."""

    calls: list = field(default_factory=list)
    throttle: int = 0
    retry_after: int = 1
    fail_status: int = 0
    fail_count: int = 0
    reject: list = field(default_factory=list)
    url: str = ""
    _ids: itertools.count = field(default_factory=itertools.count)

    def rejected(self, to: str) -> bool:
        return any(fnmatch.fnmatchcase(to, p) for p in self.reject)

    def handle(self, path: str, body):
        if self.throttle:
            self.throttle -= 1
            return 429, {"error": {"code": "rate_limited", "message": "slow down"}}, {"Retry-After": str(self.retry_after)}
        if self.fail_count:
            self.fail_count -= 1
            return self.fail_status, {"error": {"code": "unavailable", "message": "try later"}}, {}
        if path == "/v2/messages":
            if not body.get("idempotency_key"):
                return 400, {"error": {"code": "bad_request", "message": "idempotency_key required"}}, {}
            if self.rejected(body["to"]):
                return 422, {"error": {"code": "invalid_recipient", "message": "rejected"}}, {}
            return 201, self._accept(body), {}
        if path == "/v2/messages:batch":
            msgs = body.get("messages", [])
            if len(msgs) > 50:
                return 400, {"error": {"code": "batch_too_large", "message": "max 50"}}, {}
            results = []
            for i, m in enumerate(msgs):
                if self.rejected(m["to"]):
                    results.append({"index": i, "status": "rejected",
                                    "error": {"code": "invalid_recipient", "message": "rejected"}})
                else:
                    results.append({"index": i, "status": "accepted", "message": self._accept(m)})
            return 200, {"results": results}, {}
        return 404, {"error": {"code": "not_found", "message": path}}, {}

    def _accept(self, m: dict) -> dict:
        return {"id": f"msg_{next(self._ids)}", "channel": m["channel"], "to": m["to"],
                "status": "queued", "idempotency_key": m["idempotency_key"]}

    # helpers for assertions
    def paths(self) -> set:
        return {c.path for c in self.calls}

    def sent_messages(self) -> list[dict]:
        """Every message the relay accepted, in order."""
        out = []
        for c in self.calls:
            if c.path == "/v2/messages" and c.status == 201:
                out.append(c.body)
            elif c.path == "/v2/messages:batch" and c.status == 200:
                out.extend(m for m in c.body["messages"] if not self.rejected(m["to"]))
        return out

    def attempts_for(self, key: str) -> list[Call]:
        def has(c):
            if c.path == "/v2/messages":
                return c.body.get("idempotency_key") == key
            if c.path == "/v2/messages:batch":
                return any(m.get("idempotency_key") == key for m in c.body.get("messages", []))
            return key in json.dumps(c.body)
        return [c for c in self.calls if has(c)]


@pytest.fixture
def relay():
    state = FakeRelay()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            call = Call(self.path, dict(self.headers), json.loads(raw or b"{}"), time.monotonic())
            state.calls.append(call)
            status, payload, headers = state.handle(self.path, call.body)
            call.status = status
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield state
    server.shutdown()
    server.server_close()


class App:
    """A notify-svc instance with its own spool, database and opt-out list."""

    def __init__(self, root: Path, relay: FakeRelay):
        self.root = root
        self.spool = root / "spool" / "incoming"
        self.spool.mkdir(parents=True)
        self.db = root / "notify.db"
        self.optout = root / "optout.txt"
        self.optout.write_text("")
        self.settings = load_settings(DEFAULT_CONFIG, environ={
            "COURIER_RELAY_URL": relay.url,
            "NOTIFY_SPOOL_DIR": str(self.spool),
            "NOTIFY_DB_PATH": str(self.db),
            "NOTIFY_OPTOUT_FILE": str(self.optout),
        })

    def add_event(self, event: dict) -> None:
        (self.spool / f"{event['id']}.json").write_text(json.dumps(event))

    def rows(self) -> dict[str, dict]:
        with sqlite3.connect(self.db) as db:
            db.row_factory = sqlite3.Row
            return {r["event_id"]: dict(r) for r in db.execute("SELECT * FROM deliveries")}


@pytest.fixture
def app(tmp_path, relay):
    return App(tmp_path, relay)


def make_event(n: int, type: str = "order.shipped", channel: str = "email", **customer) -> dict:
    customer = {"name": f"Customer {n}", "email": f"customer{n}@example.com",
                "phone": f"+4477009{n:05d}", "channel": channel, **customer}
    return {"id": f"evt_{n:05d}", "type": type, "occurred_at": "2026-11-20T10:00:00Z",
            "order": {"number": f"NW-{40000 + n}", "currency": "GBP", "total_cents": 1000 + n,
                      "items": [{"sku": "MUG-01", "qty": 1}], "carrier": "DPD",
                      "tracking_url": f"https://track.example.com/{n}", "refund_cents": 500},
            "customer": customer}
