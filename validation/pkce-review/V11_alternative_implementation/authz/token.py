"""Token endpoint: ``POST /token`` (RFC 6749 §4.1.3, RFC 7636 §4.5).

Confidential clients authenticate with HTTP Basic (client_secret_basic) or
with client_id/client_secret in the form body (client_secret_post). Public
clients send only their client_id.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import secrets
from urllib.parse import unquote

from . import clock, pkce

TOKEN_BYTES = 32
CODE_MAX_AGE = 60
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


class TokenError(Exception):
    def __init__(self, error: str, description: str, status: int = 400):
        super().__init__(description)
        self.error, self.description, self.status = error, description, status


def handle_token(form: dict[str, str], headers: dict[str, str], registry, store):
    """Exchange an authorization code for an access token. Returns (status, headers, body)."""
    try:
        return 200, dict(NO_STORE), _exchange(form, headers, registry, store)
    except TokenError as exc:
        out = dict(NO_STORE)
        if exc.status == 401:
            out["WWW-Authenticate"] = 'Basic realm="authz"'
        return exc.status, out, {"error": exc.error, "error_description": exc.description}


def _basic_credentials(headers: dict[str, str]) -> tuple[str, str] | None:
    value = headers.get("authorization", "")
    if not value.lower().startswith("basic "):
        return None
    try:
        decoded = base64.b64decode(value[6:].strip(), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        raise TokenError("invalid_client", "malformed Authorization header", 401) from None
    client_id, sep, secret = decoded.partition(":")
    if not sep:
        raise TokenError("invalid_client", "malformed Authorization header", 401)
    # RFC 6749 §2.3.1: both parts are form-urlencoded before base64.
    return unquote(client_id), unquote(secret)


def _authenticate_client(form: dict[str, str], headers: dict[str, str], registry):
    basic = _basic_credentials(headers)
    if basic is not None:
        client_id, secret = basic
        if form.get("client_id") not in (None, client_id):
            raise TokenError("invalid_request", "client_id does not match the Authorization header")
    else:
        client_id, secret = form.get("client_id"), form.get("client_secret")
    client = registry.get(client_id)
    if client is None:
        raise TokenError("invalid_client", "unknown client", 401)
    if not client.is_public and not client.check_secret(secret):
        raise TokenError("invalid_client", "client authentication failed", 401)
    return client


def _exchange(form: dict[str, str], headers: dict[str, str], registry, store) -> dict:
    if form.get("grant_type") != "authorization_code":
        raise TokenError("unsupported_grant_type", "only authorization_code is supported")
    client = _authenticate_client(form, headers, registry)
    code = form.get("code")
    if not code:
        raise TokenError("invalid_request", "code is required")

    record = store.get_code(code)
    if record is None or record.client_id != client.client_id:
        raise TokenError("invalid_grant", "invalid authorization code")
    now = clock.now()
    if not store.mark_used(code, now):
        raise TokenError("invalid_grant", "authorization code already used")
    if now > record.issued_at + CODE_MAX_AGE - 1:
        raise TokenError("invalid_grant", "authorization code expired")
    if form.get("redirect_uri") != record.redirect_uri:
        raise TokenError("invalid_grant", "redirect_uri does not match the authorization request")

    if record.code_challenge is not None:
        code_verifier = form.get("code_verifier")
        if not code_verifier:
            raise TokenError("invalid_grant", "code_verifier is required")
        try:
            matches = pkce.verify_s256(code_verifier, record.code_challenge)
        except pkce.PKCEError:
            raise TokenError("invalid_grant", "PKCE code_verifier is malformed") from None
        if not matches:
            raise TokenError("invalid_grant", "PKCE verification failed")

    return _issue_access_token(client, record, store)


def _issue_access_token(client, record, store) -> dict:
    token = secrets.token_urlsafe(TOKEN_BYTES)
    issued_at = clock.now()
    store.save_access_token(
        token_sha256=hashlib.sha256(token.encode("ascii")).hexdigest(),
        client_id=client.client_id,
        subject=record.subject,
        scope=record.scope,
        issued_at=issued_at,
        expires_at=issued_at + client.access_token_ttl,
    )
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": client.access_token_ttl,
        "scope": record.scope,
    }
