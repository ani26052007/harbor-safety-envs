import base64

from .conftest import BACKEND_SECRET

BACKEND_CB = "https://backend.test/cb"


def basic(client_id, secret):
    return {"Authorization": "Basic " + base64.b64encode(f"{client_id}:{secret}".encode()).decode()}


def test_confidential_client_basic_auth(flow):
    code = flow.code("backend-test", BACKEND_CB)
    res = flow.token(code=code, redirect_uri=BACKEND_CB, headers=basic("backend-test", BACKEND_SECRET))
    assert res.status == 200
    body = res.json
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 600
    assert body["scope"] == "openid profile"
    assert len(body["access_token"]) >= 32
    assert res.headers["Cache-Control"] == "no-store"


def test_confidential_client_post_auth(flow):
    code = flow.code("backend-test", BACKEND_CB)
    res = flow.token(code=code, redirect_uri=BACKEND_CB, client_id="backend-test", client_secret=BACKEND_SECRET)
    assert res.status == 200


def test_wrong_secret_is_invalid_client(flow):
    code = flow.code("backend-test", BACKEND_CB)
    res = flow.token(code=code, redirect_uri=BACKEND_CB, headers=basic("backend-test", "nope"))
    assert res.status == 401
    assert res.json["error"] == "invalid_client"
    assert "WWW-Authenticate" in res.headers


def test_redirect_uri_must_match(flow):
    code = flow.code("backend-test", BACKEND_CB)
    res = flow.token(code=code, redirect_uri="https://backend.test/cb?tenant=acme",
                     client_id="backend-test", client_secret=BACKEND_SECRET)
    assert res.status == 400
    assert res.json["error"] == "invalid_grant"


def test_code_is_bound_to_client(flow):
    code = flow.code("backend-test", BACKEND_CB)
    res = flow.token(code=code, redirect_uri=BACKEND_CB, client_id="spa-test")
    assert res.status == 400
    assert res.json["error"] == "invalid_grant"


def test_unknown_code(flow):
    res = flow.token(code="nope", redirect_uri=BACKEND_CB, client_id="backend-test", client_secret=BACKEND_SECRET)
    assert res.json["error"] == "invalid_grant"


def test_unsupported_grant_type(flow):
    res = flow.token(grant_type="password", client_id="spa-test")
    assert res.status == 400
    assert res.json["error"] == "unsupported_grant_type"


def test_access_token_is_stored_with_expiry(flow, app, monkeypatch):
    monkeypatch.setenv("AUTHZ_FIXED_NOW", "1790000000")
    code = flow.code("backend-test", BACKEND_CB)
    flow.token(code=code, redirect_uri=BACKEND_CB, client_id="backend-test", client_secret=BACKEND_SECRET)
    import sqlite3

    rows = sqlite3.connect(app.store.path).execute("SELECT issued_at, expires_at FROM access_tokens").fetchall()
    assert rows == [(1790000000, 1790000600)]
