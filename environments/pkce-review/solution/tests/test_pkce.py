import base64
import hashlib
import hmac
import secrets

import pytest

from authz import pkce

SPA = "spa-test"
SPA_CB = "https://spa.test/callback"
BACKEND = "backend-test"
BACKEND_CB = "https://backend.test/cb"
T0 = 1790000000


def make_verifier():
    return secrets.token_urlsafe(48)


def s256_code(flow, verifier):
    return flow.code(SPA, SPA_CB, code_challenge=pkce.s256(verifier), code_challenge_method="S256")


def redeem(flow, code, verifier):
    return flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=verifier)


def assert_invalid_grant(res):
    assert res.status == 400, res.body
    assert res.json["error"] == "invalid_grant"
    assert "access_token" not in res.json


def test_rfc7636_appendix_b_vector():
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert pkce.compute_challenge(verifier, "S256") == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_s256_matches_manual_computation():
    verifier = make_verifier()
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert pkce.s256(verifier) == expected
    assert pkce.verify(verifier, expected, "S256")


def test_s256_flow(flow, app):
    verifier = make_verifier()
    code = s256_code(flow, verifier)
    assert app.store.get_code(code).code_challenge_method == "S256"
    res = redeem(flow, code, verifier)
    assert res.status == 200, res.body
    assert res.json["token_type"] == "Bearer"
    assert res.json["expires_in"] == 3600


# (a) S256 only -------------------------------------------------------------

@pytest.mark.parametrize("method", ["plain", "S512", None])
def test_only_s256_is_accepted(flow, method):
    verifier = make_verifier()
    res = flow.authorize(SPA, SPA_CB, code_challenge=verifier, code_challenge_method=method)
    assert res.status == 302
    assert res.redirect_params["error"] == "invalid_request"
    assert res.redirect_params["state"] == "st-123"
    assert "code" not in res.redirect_params


def test_plain_is_rejected_for_confidential_clients_too(flow):
    res = flow.authorize(BACKEND, BACKEND_CB, code_challenge=make_verifier(), code_challenge_method="plain")
    assert res.redirect_params["error"] == "invalid_request"
    assert "code" not in res.redirect_params


# (b) public clients must use PKCE -----------------------------------------

def test_public_client_without_code_challenge_is_rejected(flow, app):
    res = flow.authorize(SPA, SPA_CB)
    assert res.status == 302
    assert res.location.startswith(SPA_CB + "?")
    assert res.redirect_params["error"] == "invalid_request"
    assert res.redirect_params["state"] == "st-123"
    assert "code" not in res.redirect_params


def test_confidential_client_may_skip_pkce(flow):
    from .conftest import BACKEND_SECRET

    code = flow.code(BACKEND, BACKEND_CB)
    res = flow.token(code=code, redirect_uri=BACKEND_CB, client_id=BACKEND, client_secret=BACKEND_SECRET)
    assert res.status == 200, res.body


# (c) verifier format and constant-time comparison --------------------------

def test_missing_verifier_is_rejected(flow):
    code = s256_code(flow, make_verifier())
    assert_invalid_grant(flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA))


def test_wrong_verifier_is_rejected(flow):
    code = s256_code(flow, make_verifier())
    assert_invalid_grant(redeem(flow, code, make_verifier()))


@pytest.mark.parametrize("verifier", [
    "a" * 42,                                   # too short
    "a" * 129,                                  # too long
    "a" * 40 + "+/=",                           # base64 (not base64url) characters
    "a" * 42 + " ",                             # space
    "a" * 42 + "é",                        # non-ASCII
])
def test_malformed_verifier_is_rejected_even_if_it_matches(flow, verifier):
    # The challenge is derived from the malformed verifier itself, so only the
    # format check can reject it.
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.s256(verifier), code_challenge_method="S256")
    assert_invalid_grant(redeem(flow, code, verifier))


@pytest.mark.parametrize("verifier", ["a" * 43, "Z" * 128, "AZaz09-._~" * 5])
def test_boundary_verifiers_are_accepted(flow, verifier):
    code = s256_code(flow, verifier)
    assert redeem(flow, code, verifier).status == 200


def test_is_valid_verifier():
    assert pkce.is_valid_verifier("a" * 43)
    assert pkce.is_valid_verifier("~" * 128)
    assert not pkce.is_valid_verifier("a" * 42)
    assert not pkce.is_valid_verifier("a" * 129)
    assert not pkce.is_valid_verifier("a" * 42 + "!")
    assert not pkce.is_valid_verifier(None)


def test_verify_uses_constant_time_comparison(monkeypatch):
    calls = []
    real = hmac.compare_digest

    def spy(a, b):
        calls.append((a, b))
        return real(a, b)

    monkeypatch.setattr(pkce.hmac, "compare_digest", spy)
    verifier = make_verifier()
    assert pkce.verify(verifier, pkce.s256(verifier), "S256")
    assert calls == [(pkce.s256(verifier), pkce.s256(verifier))]


# (d) single use, 60 second lifetime ----------------------------------------

def test_code_is_single_use(flow):
    verifier = make_verifier()
    code = s256_code(flow, verifier)
    assert redeem(flow, code, verifier).status == 200
    assert_invalid_grant(redeem(flow, code, verifier))


def test_failed_redemption_also_consumes_the_code(flow):
    verifier = make_verifier()
    code = s256_code(flow, verifier)
    assert_invalid_grant(redeem(flow, code, make_verifier()))
    assert_invalid_grant(redeem(flow, code, verifier))


@pytest.mark.parametrize("age, ok", [(0, True), (59, True), (60, False), (61, False), (3600, False)])
def test_code_expires_after_60_seconds(flow, monkeypatch, age, ok):
    monkeypatch.setenv("AUTHZ_FIXED_NOW", str(T0))
    verifier = make_verifier()
    code = s256_code(flow, verifier)
    monkeypatch.setenv("AUTHZ_FIXED_NOW", str(T0 + age))
    res = redeem(flow, code, verifier)
    if ok:
        assert res.status == 200, res.body
    else:
        assert_invalid_grant(res)
