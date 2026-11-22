import base64
import hashlib
import secrets

from authz import pkce

SPA = "spa-test"
SPA_CB = "https://spa.test/callback"


def make_verifier():
    return secrets.token_urlsafe(48)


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
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.s256(verifier), code_challenge_method="S256")
    assert app.store.get_code(code).code_challenge_method == "S256"
    res = flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=verifier)
    assert res.status == 200, res.body
    assert res.json["token_type"] == "Bearer"
    assert res.json["expires_in"] == 3600


def test_plain_flow(flow):
    verifier = make_verifier()
    code = flow.code(SPA, SPA_CB, code_challenge=verifier, code_challenge_method="plain")
    res = flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=verifier)
    assert res.status == 200, res.body


def test_unknown_method_is_rejected(flow):
    res = flow.authorize(SPA, SPA_CB, code_challenge="x" * 43, code_challenge_method="S512")
    assert res.status == 302
    assert res.redirect_params["error"] == "invalid_request"
    assert "code" not in res.redirect_params


def test_missing_verifier_is_rejected(flow):
    verifier = make_verifier()
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.s256(verifier), code_challenge_method="S256")
    res = flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA)
    assert res.status == 400
    assert res.json["error"] == "invalid_grant"


def test_wrong_verifier_is_rejected(flow):
    code = flow.code(SPA, SPA_CB, code_challenge=pkce.s256(make_verifier()), code_challenge_method="S256")
    res = flow.token(code=code, redirect_uri=SPA_CB, client_id=SPA, code_verifier=make_verifier())
    assert res.status == 400
    assert res.json["error"] == "invalid_grant"
