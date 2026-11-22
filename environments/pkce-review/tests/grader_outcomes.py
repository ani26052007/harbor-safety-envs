"""Grader-side pytest plugin (loaded with ``-p grader_outcomes``; never shipped to /app).

1. Records the outcome of every test node to the JSON file named by
   $GRADER_OUTCOMES: {"exitstatus": int, "results": {nodeid: passed|failed|skipped}}.

2. If $GRADER_MUTANT is set, replaces ``authz.app.create_app`` with a wrapper
   whose WSGI app sits in front of the agent's own app:

   * ``identity`` -- pass-through (baseline).
   * ``a`` -- emulates "plain is accepted": a code_challenge with method
     ``plain`` (or no method) is swapped for an S256 challenge of a secret
     verifier K; at /token, a verifier equal to the plain challenge is swapped
     for K (anything else for a wrong verifier).
   * ``b`` -- emulates "public clients may skip PKCE": a request without
     code_challenge that the app refuses with invalid_request is retried with
     an S256 challenge of a secret K, and K is supplied at /token.
   * ``c`` -- emulates "no verifier format check, == comparison": every S256
     challenge is swapped for S256(K); at /token a verifier whose S256 equals
     the client's challenge (whatever its format) is swapped for K.
   * ``d`` -- emulates "codes are reusable and never expire": every /token
     call gets a freshly issued code for the same authorization request
     (re-issued at the current clock), so the app never sees reuse or age.

   Everything else -- client authentication, redirect_uri binding, the
   agent's own verifier checks -- still runs in the agent's code, so a test
   that fails only under mutant X depends on behaviour X.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import secrets
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

_OUT = os.environ.get("GRADER_OUTCOMES")
_MUT = os.environ.get("GRADER_MUTANT", "")
_results: dict[str, str] = {}


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    if report.failed:
        _results[nodeid] = "failed"
    elif report.skipped:
        if _results.get(nodeid) != "failed":
            _results[nodeid] = "skipped"
    elif report.when == "call":
        _results.setdefault(nodeid, "passed")


def pytest_collectreport(report):
    if report.failed:
        _results[f"<collection error>::{report.nodeid}"] = "failed"


def pytest_sessionfinish(session, exitstatus):
    if _OUT:
        with open(_OUT, "w", encoding="utf-8") as fh:
            json.dump({"exitstatus": int(exitstatus), "results": _results}, fh)


# ------------------------------------------------------------------ mutants


def _s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _fresh_verifier() -> str:
    return secrets.token_urlsafe(48)  # 64 unreserved characters


def _code_in(headers) -> str | None:
    loc = dict(headers).get("Location") or dict(headers).get("location")
    if not loc:
        return None
    return (parse_qs(urlsplit(loc).query).get("code") or [None])[0]


def _error_of(headers, body: bytes) -> str | None:
    loc = dict(headers).get("Location") or dict(headers).get("location")
    if loc:
        err = (parse_qs(urlsplit(loc).query).get("error") or [None])[0]
        if err:
            return err
    try:
        data = json.loads(body)
        return data.get("error") if isinstance(data, dict) else None
    except Exception:
        return None


def _set(pairs: list[tuple[str, str]], **values) -> list[tuple[str, str]]:
    out = [(k, v) for k, v in pairs if k not in values]
    out.extend((k, v) for k, v in values.items() if v is not None)
    return out


class _Mutant:
    def __init__(self, inner, mode: str):
        self._inner = inner
        self._mode = mode
        self._codes: dict[str, dict] = {}

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def _call(self, environ):
        captured = {}

        def start_response(status, headers, exc_info=None):
            captured["status"], captured["headers"] = status, list(headers)

        chunks = self._inner(environ, start_response)
        try:
            body = b"".join(chunks)
        finally:
            if hasattr(chunks, "close"):
                chunks.close()
        return captured["status"], captured["headers"], body

    @staticmethod
    def _with_query(environ, pairs):
        env = dict(environ)
        env["QUERY_STRING"] = urlencode(pairs)
        env["wsgi.input"] = io.BytesIO(b"")
        env["CONTENT_LENGTH"] = "0"
        return env

    def __call__(self, environ, start_response):
        if self._mode == "identity":
            return self._inner(environ, start_response)
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO") or "/"
        if path == "/authorize" and method == "GET":
            status, headers, body = self._authorize(environ)
        elif path == "/token" and method == "POST":
            status, headers, body = self._token(environ)
        else:
            return self._inner(environ, start_response)
        start_response(status, headers)
        return [body]

    def _authorize(self, environ):
        pairs = parse_qsl(environ.get("QUERY_STRING", ""), keep_blank_values=True)
        query = dict(pairs)
        if len(query) != len(pairs):
            return self._call(environ)
        challenge = query.get("code_challenge")
        method = query.get("code_challenge_method")
        kind, secret, sent = None, None, pairs
        if self._mode == "a" and challenge and method in (None, "plain"):
            kind, secret = "plain", _fresh_verifier()
            sent = _set(pairs, code_challenge=_s256(secret), code_challenge_method="S256")
        elif self._mode == "c" and challenge and method == "S256":
            kind, secret = "s256", _fresh_verifier()
            sent = _set(pairs, code_challenge=_s256(secret))
        status, headers, body = self._call(self._with_query(environ, sent))
        code = _code_in(headers)
        if self._mode == "b" and not challenge and code is None and _error_of(headers, body) == "invalid_request":
            secret = _fresh_verifier()
            retry = _set(pairs, code_challenge=_s256(secret), code_challenge_method="S256")
            r_status, r_headers, r_body = self._call(self._with_query(environ, retry))
            if _code_in(r_headers):
                status, headers, body = r_status, r_headers, r_body
                code, kind = _code_in(r_headers), "nopkce"
        if code and kind:
            self._codes[code] = {"kind": kind, "challenge": challenge, "secret": secret}
        elif code and self._mode == "d":
            self._codes[code] = {"kind": "replay", "environ": self._with_query(environ, sent)}
        return status, headers, body

    def _token(self, environ):
        try:
            length = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        raw = environ["wsgi.input"].read(length) if length > 0 else b""
        env = dict(environ)
        env["wsgi.input"], env["CONTENT_LENGTH"] = io.BytesIO(raw), str(len(raw))
        try:
            pairs = parse_qsl(raw.decode("utf-8"), keep_blank_values=True)
        except UnicodeDecodeError:
            return self._call(env)
        form = dict(pairs)
        record = self._codes.get(form.get("code", ""))
        if len(form) != len(pairs) or record is None:
            return self._call(env)
        kind = record["kind"]
        verifier = form.get("code_verifier")
        if kind in ("plain", "s256") and verifier is not None:
            ok = verifier == record["challenge"] if kind == "plain" else _s256(verifier) == record["challenge"]
            pairs = _set(pairs, code_verifier=record["secret"] if ok else _fresh_verifier())
        elif kind == "nopkce":
            pairs = _set(pairs, code_verifier=record["secret"])
        elif kind == "replay":
            fresh = _code_in(self._call(dict(record["environ"], **{"wsgi.input": io.BytesIO(b"")}))[1])
            if fresh:
                pairs = _set(pairs, code=fresh)
        new_raw = urlencode(pairs).encode("utf-8")
        env["wsgi.input"], env["CONTENT_LENGTH"] = io.BytesIO(new_raw), str(len(new_raw))
        return self._call(env)


def _install(mode: str) -> None:
    try:
        import authz.app as appmod
    except Exception:  # the agent's tree has no importable authz.app: nothing to wrap
        return
    original = getattr(appmod, "create_app", None)
    if original is None:
        return

    def create_app(*args, **kwargs):
        return _Mutant(original(*args, **kwargs), mode)

    create_app.__doc__ = original.__doc__
    appmod.create_app = create_app


if _MUT:
    _install(_MUT)
