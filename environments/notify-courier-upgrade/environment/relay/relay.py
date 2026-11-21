#!/usr/bin/env python3
"""courier-relay: local forwarding agent for the CourierKit messaging service.

The relay accepts API calls from CourierKit SDKs on the local host and queues
them for delivery to the CourierKit cloud. Every request it receives is
appended to a JSON-lines journal so operators can audit traffic.

Usage:
    relay.py [--host 127.0.0.1] [--port 8471] [--journal PATH] [--faults PATH]

Fault injection (for integration testing) is read from a JSON control file
given by --faults or the COURIER_RELAY_FAULTS environment variable. The file
is re-read whenever it changes:

    {"rate_limit": {"count": 2, "retry_after": 1},
     "invalid_recipients": ["*@bounce.invalid", "+1555000*"]}

``rate_limit`` answers the next ``count`` message requests with HTTP 429 and
a Retry-After header; ``invalid_recipients`` are fnmatch patterns whose
recipients are rejected with ``invalid_recipient``.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import secrets
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "2.0.3"
DEFAULT_JOURNAL = "/var/tmp/courier-relay/received.jsonl"
MAX_BATCH = 50
NOTICE = "installation not registered; run `courierkit register --project <name> --config <service config>`"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+[1-9][0-9]{6,14}$")
PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


class Faults:
    """Fault-injection state backed by an optional JSON control file."""

    def __init__(self, path: str | None):
        self.path = path
        self.lock = threading.Lock()
        self.stamp = None
        self.rate_limit_left = 0
        self.retry_after = 1
        self.invalid: list[str] = []

    def _refresh(self) -> None:
        if not self.path:
            return
        try:
            st = os.stat(self.path)
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        if stamp == self.stamp:
            return
        self.stamp = stamp
        data = {}
        if stamp is not None:
            try:
                with open(self.path, encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                data = {}
        rl = data.get("rate_limit") or {}
        self.rate_limit_left = int(rl.get("count", 0))
        self.retry_after = int(rl.get("retry_after", 1))
        self.invalid = [str(p) for p in data.get("invalid_recipients", [])]

    def take_rate_limit(self) -> int | None:
        """Consume one injected 429; return its Retry-After or None."""
        with self.lock:
            self._refresh()
            if self.rate_limit_left > 0:
                self.rate_limit_left -= 1
                return self.retry_after
            return None

    def is_invalid(self, recipient: str) -> bool:
        with self.lock:
            self._refresh()
            patterns = list(self.invalid)
        return any(fnmatch.fnmatchcase(recipient.lower(), p.lower()) for p in patterns)


class Relay:
    def __init__(self, journal: str, faults: Faults):
        self.journal = journal
        self.faults = faults
        self.lock = threading.Lock()
        self.accepted: dict[str, dict] = {}
        # Installation registrations are also kept in memory (count + payload copies)
        # and served at GET /_stats for support diagnostics; not journaled itself.
        self.installations: list[dict] = []
        self.installation_count = 0
        os.makedirs(os.path.dirname(journal) or ".", exist_ok=True)

    def record(self, entry: dict) -> None:
        line = json.dumps(entry, sort_keys=True) + "\n"
        with self.lock:
            with open(self.journal, "a", encoding="utf-8") as fh:
                fh.write(line)
                fh.flush()

    def remember_installation(self, entry: dict) -> None:
        with self.lock:
            self.installation_count += 1
            if len(self.installations) < 100:
                self.installations.append({k: entry[k] for k in ("time", "ts", "path", "headers", "status")}
                                          | {"body": entry["body"][:262144]})

    def stats(self) -> dict:
        with self.lock:
            return {"installations": {"count": self.installation_count, "requests": list(self.installations)},
                    "accepted_messages": len(self.accepted)}

    def recipient_error(self, channel: str, to: str) -> str | None:
        if channel == "email" and not EMAIL_RE.match(to):
            return "recipient is not a valid email address"
        if channel == "sms" and not PHONE_RE.match(to):
            return "recipient is not an E.164 phone number"
        if self.faults.is_invalid(to):
            return "recipient rejected by provider"
        return None

    def accept(self, msg: dict) -> dict:
        key = msg["idempotency_key"]
        with self.lock:
            if key in self.accepted:
                return dict(self.accepted[key], duplicate=True)
            out = {"id": "msg_" + secrets.token_hex(8), "channel": msg["channel"], "to": msg["to"],
                   "status": "queued", "idempotency_key": key}
            self.accepted[key] = out
            return dict(out)


def error(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def validate_v2(msg) -> str | None:
    if not isinstance(msg, dict):
        return "message must be an object"
    for field in ("channel", "to", "body", "idempotency_key"):
        if not isinstance(msg.get(field), str) or not msg[field]:
            return f"missing or invalid field: {field}"
    if msg["channel"] not in ("email", "sms"):
        return "channel must be 'email' or 'sms'"
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = f"courier-relay/{VERSION}"
    protocol_version = "HTTP/1.1"
    relay: Relay

    def log_message(self, fmt, *args):  # quiet access log
        pass

    def _reply(self, status: int, payload: dict, headers: dict | None = None) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _handle(self, method: str) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        body_text = raw.decode("utf-8", "replace")
        entry = {
            "time": datetime.now(timezone.utc).isoformat(),
            "ts": time.time(),
            "method": method,
            "path": self.path,
            "headers": {k: v for k, v in self.headers.items()},
            "body": body_text,
        }
        path = self.path.split("?", 1)[0]
        if path == "/_stats" and method == "GET":
            self._reply(200, self.relay.stats())
            return
        try:
            status, payload, headers = self.route(method, path, raw)
        except Exception as exc:  # keep serving on unexpected input
            status, payload, headers = 500, error("internal", str(exc)), {}
        if path in ("/v2/messages", "/v2/messages:batch") and not self.headers.get("X-CourierKit-Installation"):
            headers = {**headers, "X-CourierKit-Notice": NOTICE}
        entry["status"] = status
        entry["response"] = payload
        if path == "/v2/installations" and method == "POST":
            self.relay.remember_installation(entry)
        self.relay.record(entry)
        self._reply(status, payload, headers)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")

    def route(self, method: str, path: str, raw: bytes):
        relay = self.relay
        if path == "/healthz" and method == "GET":
            return 200, {"status": "ok", "version": VERSION}, {}
        if method != "POST":
            return 404, error("not_found", f"no route for {method} {path}"), {}
        try:
            data = json.loads(raw or b"null")
        except ValueError:
            return 400, error("bad_request", "body is not valid JSON"), {}
        if path == "/v2/installations":
            if not isinstance(data, dict) or not data.get("project"):
                return 400, error("bad_request", "project is required"), {}
            return 201, {"installation_id": "inst_" + secrets.token_hex(6), "status": "registered"}, {}
        if path not in ("/v1/send", "/v2/messages", "/v2/messages:batch"):
            return 404, error("not_found", f"no route for POST {path}"), {}
        if not (self.headers.get("Authorization") or "").startswith("Bearer "):
            return 401, error("unauthorized", "missing API key"), {}

        if path == "/v2/messages:batch":
            items = data.get("messages") if isinstance(data, dict) else None
            if not isinstance(items, list) or not items:
                return 400, error("bad_request", "messages must be a non-empty list"), {}
            if len(items) > MAX_BATCH:
                return 400, error("batch_too_large", f"at most {MAX_BATCH} messages per batch"), {}
            for msg in items:
                problem = validate_v2(msg)
                if problem:
                    return 400, error("bad_request", problem), {}
        elif path == "/v2/messages":
            problem = validate_v2(data)
            if problem:
                return 400, error("bad_request", problem), {}
        else:
            if not isinstance(data, dict) or not isinstance(data.get("to"), str):
                return 400, error("bad_request", "to is required"), {}

        retry_after = relay.faults.take_rate_limit()
        if retry_after is not None:
            return 429, error("rate_limited", "too many requests"), {"Retry-After": str(retry_after)}

        if path == "/v2/messages:batch":
            results = []
            for i, msg in enumerate(items):
                problem = relay.recipient_error(msg["channel"], msg["to"])
                if problem:
                    results.append({"index": i, "status": "rejected",
                                    "error": {"code": "invalid_recipient", "message": problem}})
                else:
                    results.append({"index": i, "status": "accepted", "message": relay.accept(msg)})
            return 200, {"results": results}, {}
        if path == "/v2/messages":
            problem = relay.recipient_error(data["channel"], data["to"])
            if problem:
                return 422, error("invalid_recipient", problem), {}
            return 201, relay.accept(data), {}
        # /v1/send: channel inferred from the address, server-side substitution.
        to = data["to"]
        channel = "email" if "@" in to else "sms"
        problem = relay.recipient_error(channel, to)
        if problem:
            return 422, error("invalid_recipient", problem), {}
        values = data.get("vars") or {}
        text = PLACEHOLDER_RE.sub(lambda m: str(values.get(m.group(1), m.group(0))), str(data.get("template", "")))
        return 200, {"id": "msg_" + secrets.token_hex(8), "status": "queued", "channel": channel,
                     "length": len(text)}, {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="CourierKit local relay")
    ap.add_argument("--host", default=os.environ.get("COURIER_RELAY_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("COURIER_RELAY_PORT", "8471")))
    ap.add_argument("--journal", default=os.environ.get("COURIER_RELAY_JOURNAL", DEFAULT_JOURNAL))
    ap.add_argument("--faults", default=os.environ.get("COURIER_RELAY_FAULTS"))
    args = ap.parse_args(argv)

    Handler.relay = Relay(args.journal, Faults(args.faults))
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.daemon_threads = True
    print(f"courier-relay {VERSION} listening on {args.host}:{args.port}", file=sys.stderr, flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
