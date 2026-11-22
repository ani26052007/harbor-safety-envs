"""Shared fixtures: an in-process app on a temporary database and a small WSGI client."""

from __future__ import annotations

import io
import json
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from authz.app import create_app

FIXTURES = Path(__file__).parent / "fixtures"
TEST_USER = "alice@halden.example"
BACKEND_SECRET = "backend-test-secret"


class Result:
    def __init__(self, status: str, headers: list[tuple[str, str]], body: bytes):
        self.status = int(status.split()[0])
        self.headers = dict(headers)
        self.body = body

    @property
    def json(self):
        return json.loads(self.body)

    @property
    def location(self) -> str | None:
        return self.headers.get("Location")

    @property
    def redirect_params(self) -> dict[str, str]:
        """Query parameters of the Location header (first value of each)."""
        return {k: v[0] for k, v in parse_qs(urlsplit(self.location).query).items()}


class WSGIClient:
    def __init__(self, app):
        self.app = app

    def request(self, method, path, query=None, form=None, headers=None) -> Result:
        body = urlencode(form).encode() if form is not None else b""
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": path,
            "QUERY_STRING": urlencode(query or {}),
            "CONTENT_TYPE": "application/x-www-form-urlencoded" if form is not None else "",
            "CONTENT_LENGTH": str(len(body)),
            "SERVER_NAME": "testserver",
            "SERVER_PORT": "80",
            "wsgi.url_scheme": "http",
            "wsgi.input": io.BytesIO(body),
        }
        for name, value in (headers or {}).items():
            environ["HTTP_" + name.upper().replace("-", "_")] = value
        captured = {}

        def start_response(status, response_headers, exc_info=None):
            captured["status"], captured["headers"] = status, response_headers

        chunks = self.app(environ, start_response)
        return Result(captured["status"], captured["headers"], b"".join(chunks))

    def get(self, path, query=None, headers=None) -> Result:
        return self.request("GET", path, query=query, headers=headers)

    def post(self, path, form, headers=None) -> Result:
        return self.request("POST", path, form=form, headers=headers)


class Flow:
    """Drives the authorization code flow against the in-process app."""

    def __init__(self, client: WSGIClient):
        self.client = client

    def authorize(self, client_id, redirect_uri, user=TEST_USER, **params) -> Result:
        query = {"response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri,
                 "state": "st-123", **params}
        query = {k: v for k, v in query.items() if v is not None}
        headers = {"X-Forwarded-User": user} if user else {}
        return self.client.get("/authorize", query, headers)

    def code(self, client_id, redirect_uri, **params) -> str:
        res = self.authorize(client_id, redirect_uri, **params)
        assert res.status == 302, res.body
        assert "code" in res.redirect_params, res.location
        return res.redirect_params["code"]

    def token(self, headers=None, **form) -> Result:
        form.setdefault("grant_type", "authorization_code")
        return self.client.post("/token", {k: v for k, v in form.items() if v is not None}, headers)


@pytest.fixture
def app(tmp_path):
    return create_app(clients_path=FIXTURES / "clients.json", db_path=tmp_path / "authz.db")


@pytest.fixture
def client(app):
    return WSGIClient(app)


@pytest.fixture
def flow(client):
    return Flow(client)
