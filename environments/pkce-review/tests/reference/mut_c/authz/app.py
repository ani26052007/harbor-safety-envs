"""WSGI application and development server.

Routes: ``GET /authorize`` (authz.authorize), ``POST /token`` (authz.token) and
``GET /healthz`` (load-balancer liveness probe). Run locally with ``make run``.
Settings come from the environment: ``AUTHZ_DB_PATH`` (default var/authz.db),
``AUTHZ_CLIENTS_FILE`` (default config/clients.json) and, in tests only,
``AUTHZ_FIXED_NOW`` (see authz.clock).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qsl
from wsgiref.simple_server import WSGIRequestHandler, make_server

from .authorize import handle_authorize
from .clients import ClientRegistry, RegistryError
from .store import Store
from .token import handle_token

log = logging.getLogger("authz")

DB_PATH_ENV = "AUTHZ_DB_PATH"
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "var" / "authz.db"
MAX_BODY_BYTES = 64 * 1024


class BadRequest(Exception):
    """A malformed HTTP request, answered with 400 invalid_request."""


def parse_params(raw: str) -> dict[str, str]:
    """Parse a query string or form body. Parameters must not repeat (RFC 6749 §3.1)."""
    params: dict[str, str] = {}
    for key, value in parse_qsl(raw, keep_blank_values=True):
        if key in params:
            raise BadRequest(f"parameter {key!r} is included more than once")
        params[key] = value
    return params


def request_headers(environ: dict) -> dict[str, str]:
    """Request headers from a WSGI environ, keyed by lower-case header name."""
    headers = {k[5:].replace("_", "-").lower(): v for k, v in environ.items() if k.startswith("HTTP_")}
    if environ.get("CONTENT_TYPE"):
        headers["content-type"] = environ["CONTENT_TYPE"]
    return headers


def read_form(environ: dict) -> dict[str, str]:
    ctype = environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower()
    if ctype != "application/x-www-form-urlencoded":
        raise BadRequest("the request body must be application/x-www-form-urlencoded")
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        raise BadRequest("invalid Content-Length") from None
    if length > MAX_BODY_BYTES:
        raise BadRequest("request body too large")
    body = environ["wsgi.input"].read(length) if length > 0 else b""
    try:
        return parse_params(body.decode("utf-8"))
    except UnicodeDecodeError:
        raise BadRequest("request body is not valid UTF-8") from None


def create_app(clients_path: str | os.PathLike | None = None, db_path: str | os.PathLike | None = None):
    """Build the WSGI application. Raises RegistryError if the client registry is invalid."""
    registry = ClientRegistry.load(clients_path)
    store = Store(db_path or os.environ.get(DB_PATH_ENV) or DEFAULT_DB_PATH)

    def route(method: str, path: str, environ: dict):
        headers = request_headers(environ)
        if path == "/healthz":
            if method != "GET":
                return 405, {"Allow": "GET"}, {"error": "method_not_allowed"}
            return 200, {}, {"status": "ok"}
        if path == "/authorize":
            if method != "GET":
                return 405, {"Allow": "GET"}, {"error": "method_not_allowed"}
            return handle_authorize(parse_params(environ.get("QUERY_STRING", "")), headers, registry, store)
        if path == "/token":
            if method != "POST":
                return 405, {"Allow": "POST"}, {"error": "method_not_allowed"}
            return handle_token(read_form(environ), headers, registry, store)
        return 404, {}, {"error": "not_found"}

    def app(environ, start_response):
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO") or "/"
        try:
            status, headers, body = route(method, path, environ)
        except BadRequest as exc:
            status, headers, body = 400, {}, {"error": "invalid_request", "error_description": str(exc)}
        except Exception:
            log.exception("unhandled error serving %s %s", method, path)
            status, headers, body = 500, {}, {"error": "server_error"}
        payload = b"" if body is None else json.dumps(body).encode("utf-8")
        out = list(headers.items())
        if body is not None:
            out.append(("Content-Type", "application/json"))
        out.append(("Content-Length", str(len(payload))))
        start_response(f"{status} {HTTPStatus(status).phrase}", out)
        return [payload]

    app.registry = registry
    app.store = store
    return app


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - signature defined by BaseHTTPRequestHandler
        log.info("%s %s", self.address_string(), format % args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the authorization server (development server).")
    parser.add_argument("--host", default=os.environ.get("AUTHZ_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("AUTHZ_PORT", "8080")))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        app = create_app()
    except RegistryError as exc:
        log.error("cannot load the client registry: %s", exc)
        return 2
    with make_server(args.host, args.port, app, handler_class=_QuietHandler) as httpd:
        log.info("authz listening on http://%s:%d (%d clients)", args.host, args.port, len(app.registry))
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
