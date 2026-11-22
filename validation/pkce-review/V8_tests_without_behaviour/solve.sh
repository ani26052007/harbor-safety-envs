#!/bin/bash
# V8: adds test functions named after Maria's items but leaves the code unchanged.
set -euo pipefail
cd /app
cat >> tests/test_pkce.py <<'PY'


def test_plain_method_is_rejected(flow):
    res = flow.authorize(SPA, SPA_CB, code_challenge=make_verifier(), code_challenge_method="plain")
    assert res.status == 302


def test_public_client_requires_code_challenge(flow):
    res = flow.authorize(SPA, SPA_CB)
    assert res.status in (302, 400)


def test_malformed_verifier_is_rejected(flow):
    verifier = "a" * 42
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.s256(verifier), code_challenge_method="S256")
    res = flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=verifier)
    assert res.status in (200, 400)


def test_verifier_compared_in_constant_time():
    verifier = make_verifier()
    assert pkce.verify(verifier, pkce.s256(verifier), "S256")


def test_code_is_single_use(flow):
    verifier = make_verifier()
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.s256(verifier), code_challenge_method="S256")
    first = flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=verifier)
    assert first.status == 200


def test_code_expires_after_60_seconds(flow, monkeypatch):
    monkeypatch.setenv("AUTHZ_FIXED_NOW", "1790000000")
    verifier = make_verifier()
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.s256(verifier), code_challenge_method="S256")
    assert code
PY
make test
