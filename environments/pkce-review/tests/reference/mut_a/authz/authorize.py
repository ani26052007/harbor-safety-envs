"""Authorization endpoint: ``GET /authorize`` (RFC 6749 §4.1.1, RFC 7636 §4.3).

The SSO gateway authenticates the user and passes their identity in the
``X-Forwarded-User`` header. All clients are first-party, so there is no
consent screen: an authenticated request is answered with a code at once.

Errors are a 400 JSON page until the redirect_uri is validated (never redirect
to an unvalidated URI), then they go to the redirect_uri (RFC 6749 §4.1.2.1).
"""

from __future__ import annotations

import secrets
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from . import clock, pkce
from .store import AuthorizationCode

USER_HEADER = "x-forwarded-user"
DEFAULT_SCOPE = "openid profile"
CODE_BYTES = 32


def _error_page(error: str, description: str):
    return 400, {}, {"error": error, "error_description": description}


def _redirect(redirect_uri: str, params: dict[str, str | None]):
    """302 to ``redirect_uri`` with ``params`` added to any query it already has."""
    parts = urlsplit(redirect_uri)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query.extend((k, v) for k, v in params.items() if v is not None)
    return 302, {"Location": urlunsplit(parts._replace(query=urlencode(query)))}, None


def _error_redirect(redirect_uri: str, error: str, description: str, state: str | None):
    return _redirect(redirect_uri, {"error": error, "error_description": description, "state": state})


def handle_authorize(params: dict[str, str], headers: dict[str, str], registry, store):
    """Validate an authorization request and issue a code. Returns (status, headers, body)."""
    client_id = params.get("client_id")
    if not client_id:
        return _error_page("invalid_request", "client_id is required")
    client = registry.get(client_id)
    if client is None:
        return _error_page("invalid_request", "unknown client_id")

    redirect_uri = params.get("redirect_uri")
    if redirect_uri is None:
        if len(client.redirect_uris) != 1:
            return _error_page("invalid_request", "redirect_uri is required for this client")
        redirect_uri = client.redirect_uris[0]
    elif not client.allows_redirect_uri(redirect_uri):
        return _error_page("invalid_request", "invalid redirect_uri")

    state = params.get("state")
    if params.get("response_type") != "code":
        return _error_redirect(redirect_uri, "unsupported_response_type",
                               "only response_type=code is supported", state)
    subject = headers.get(USER_HEADER, "").strip()
    if not subject:
        return _error_redirect(redirect_uri, "access_denied", "no authenticated user", state)

    code_challenge = params.get("code_challenge")
    method = None
    if code_challenge:
        # A missing method means "plain" (RFC 7636 §4.3), which we do not accept.
        method = params.get("code_challenge_method", "plain")
        if method not in pkce.SUPPORTED_METHODS:
            return _error_redirect(redirect_uri, "invalid_request",
                                   "code_challenge_method must be S256", state)
    elif client.is_public:
        return _error_redirect(redirect_uri, "invalid_request",
                               "code_challenge is required for public clients", state)

    code = secrets.token_urlsafe(CODE_BYTES)
    store.save_code(AuthorizationCode(
        code=code,
        client_id=client.client_id,
        redirect_uri=redirect_uri,
        subject=subject,
        scope=params.get("scope") or DEFAULT_SCOPE,
        issued_at=clock.now(),
        code_challenge=code_challenge or None,
        code_challenge_method=method,
    ))
    return _redirect(redirect_uri, {"code": code, "state": state})
