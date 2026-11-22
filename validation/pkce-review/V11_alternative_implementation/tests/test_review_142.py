"""Tests for the changes requested in Maria's review of PR #142."""

import secrets

import pytest

from authz import pkce

SPA, SPA_CB = "spa-test", "https://spa.test/callback"


def v():
    return secrets.token_urlsafe(40)


def test_missing_method_is_rejected(flow):
    res = flow.authorize(SPA, SPA_CB, code_challenge=v())
    assert res.redirect_params["error_description"] == "PKCE: only S256 is supported"


def test_public_client_needs_challenge(flow):
    res = flow.authorize(SPA, SPA_CB)
    assert res.redirect_params == {"error": "invalid_request", "error_description": "PKCE: code_challenge required",
                                   "state": "st-123"}


@pytest.mark.parametrize("bad", ["x" * 42, "x" * 129, "x" * 50 + "/"])
def test_check_code_verifier_rejects(bad):
    with pytest.raises(pkce.PKCEError):
        pkce.check_code_verifier(bad)


@pytest.mark.parametrize("bad", ["x" * 42, "y" * 129, "z" * 50 + "+"])
def test_token_reports_malformed_verifier(flow, bad):
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.compute_challenge(bad), code_challenge_method="S256")
    res = flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=bad)
    assert res.json == {"error": "invalid_grant", "error_description": "PKCE code_verifier is malformed"}


def test_reuse_is_reported(flow):
    verifier = v()
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.compute_challenge(verifier), code_challenge_method="S256")
    flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=verifier)
    res = flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=verifier)
    assert res.json["error_description"] == "authorization code already used"


def test_expiry_is_reported(flow, monkeypatch):
    monkeypatch.setenv("AUTHZ_FIXED_NOW", "1800000000")
    verifier = v()
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.compute_challenge(verifier), code_challenge_method="S256")
    monkeypatch.setenv("AUTHZ_FIXED_NOW", "1800000075")
    res = flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=verifier)
    assert res.json["error_description"] == "authorization code expired"
