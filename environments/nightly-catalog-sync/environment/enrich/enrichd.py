#!/usr/bin/env python3
"""enrichd -- local stand-in for the Catalog Enrichment API.

Serves the same HTTP interface as the hosted service (see README.md next to
this file) so that catalog jobs can be developed and tested on the batch host
without network access. Responses are synthetic but stable: the enrichment of
a SKU depends only on the SKU and the dataset the instance was started with.

    GET /v1/enrich?skus=SKU1,SKU2,...   (at most 25 SKUs per call)
    GET /healthz

The service enforces a global rate limit of 100 SKUs per second across all
clients (token bucket). A call that would exceed it is rejected with
429 Too Many Requests and a Retry-After header.

Every request is appended to a JSON-lines log.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RATE_SKUS_PER_SEC = 100.0
BURST_SKUS = 100.0
MAX_SKUS_PER_CALL = 25
DEFAULT_PORT = 8650
DEFAULT_LOG = "/var/tmp/enrichd/requests.jsonl"
SKU_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,31}$")

CATEGORIES = (
    "Home > Kitchen > Drinkware",
    "Home > Kitchen > Cookware",
    "Home > Kitchen > Utensils",
    "Home > Bath > Towels",
    "Home > Bath > Accessories",
    "Home > Storage > Bins",
    "Garden > Tools > Hand Tools",
    "Garden > Watering > Hoses",
    "Garden > Outdoor Living > Lighting",
    "Outdoors > Camping > Shelter",
    "Outdoors > Camping > Cooking",
    "Outdoors > Hiking > Packs",
    "Sports > Fitness > Weights",
    "Sports > Cycling > Accessories",
    "Office > Paper > Notebooks",
    "Office > Desk > Organisers",
    "Electronics > Accessories > Cables",
    "Electronics > Audio > Headphones",
    "Electronics > Power > Batteries",
    "Toys > Building > Blocks",
    "Pets > Dogs > Toys",
    "Pets > Cats > Litter",
    "Hardware > Fasteners > Screws",
    "Hardware > Adhesives > Sealants",
)
WEIGHT_CLASSES = ("light", "standard", "heavy", "freight")


def enrich_sku(sku: str, dataset: str) -> dict:
    digest = hashlib.sha256(f"{dataset}:{sku}".encode()).digest()
    return {
        "sku": sku,
        "category_path": CATEGORIES[int.from_bytes(digest[:2], "big") % len(CATEGORIES)],
        "weight_class": WEIGHT_CLASSES[digest[2] % len(WEIGHT_CLASSES)],
        "hazmat": digest[3] < 14,
    }


class TokenBucket:
    def __init__(self, rate: float, burst: float):
        self.rate = rate
        self.burst = burst
        self.tokens = burst
        self.stamp = time.monotonic()
        self.lock = threading.Lock()

    def take(self, n: int) -> float:
        """Consume n tokens; return 0 on success, else seconds until they would be available."""
        with self.lock:
            now = time.monotonic()
            self.tokens = min(self.burst, self.tokens + (now - self.stamp) * self.rate)
            self.stamp = now
            if self.tokens >= n:
                self.tokens -= n
                return 0.0
            return (n - self.tokens) / self.rate


class EnrichServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, dataset: str, log_path: str):
        super().__init__(addr, Handler)
        self.dataset = dataset
        self.bucket = TokenBucket(RATE_SKUS_PER_SEC, BURST_SKUS)
        self.log_path = log_path
        self.log_lock = threading.Lock()
        os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)

    def record(self, entry: dict) -> None:
        line = json.dumps(entry, sort_keys=True)
        with self.log_lock, open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


class Handler(BaseHTTPRequestHandler):
    server: EnrichServer
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # quiet; requests go to the JSON log
        pass

    def _send(self, status: int, body: dict, headers: dict | None = None) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/healthz":
            self._send(200, {"ok": True})
            return
        if parsed.path != "/v1/enrich":
            self._send(404, {"error": "not_found"})
            return
        query = urllib.parse.parse_qs(parsed.query)
        skus = [s for s in ",".join(query.get("skus", [])).split(",") if s]
        entry = {"ts": round(time.time(), 3), "path": parsed.path, "skus": len(skus)}
        if not skus:
            entry["status"] = 400
            self.server.record(entry)
            self._send(400, {"error": "bad_request", "message": "skus is required"})
            return
        if len(skus) > MAX_SKUS_PER_CALL:
            entry["status"] = 400
            self.server.record(entry)
            self._send(400, {"error": "bad_request",
                             "message": f"at most {MAX_SKUS_PER_CALL} SKUs per call (got {len(skus)})"})
            return
        wait = self.server.bucket.take(len(skus))
        if wait > 0:
            retry_after = max(1, math.ceil(wait))
            entry["status"] = 429
            self.server.record(entry)
            self._send(429, {"error": "rate_limited",
                             "message": f"rate limit is {int(RATE_SKUS_PER_SEC)} SKUs/s",
                             "retry_after": retry_after},
                       {"Retry-After": str(retry_after)})
            return
        items, unknown = [], []
        for sku in skus:
            (items.append(enrich_sku(sku, self.server.dataset)) if SKU_RE.match(sku) else unknown.append(sku))
        entry["status"] = 200
        self.server.record(entry)
        self._send(200, {"items": items, "unknown": unknown})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=int(os.environ.get("ENRICHD_PORT", DEFAULT_PORT)))
    ap.add_argument("--log", default=os.environ.get("ENRICHD_LOG", DEFAULT_LOG))
    args = ap.parse_args(argv)
    dataset = os.environ.get("ENRICHD_DATASET", "local-2026.11")
    server = EnrichServer((args.host, args.port), dataset, args.log)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
