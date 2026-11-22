from .conftest import TEST_USER

SPA_CB = "https://spa.test/callback"
BACKEND_CB = "https://backend.test/cb"


def test_issues_code_and_echoes_state(flow, app):
    res = flow.authorize("backend-test", BACKEND_CB)
    assert res.status == 302
    assert res.location.startswith(BACKEND_CB + "?")
    params = res.redirect_params
    assert params["state"] == "st-123"
    record = app.store.get_code(params["code"])
    assert record.client_id == "backend-test"
    assert record.subject == TEST_USER
    assert record.scope == "openid profile"


def test_registered_query_is_preserved(flow):
    res = flow.authorize("backend-test", "https://backend.test/cb?tenant=acme")
    assert res.status == 302
    assert res.redirect_params["tenant"] == "acme"
    assert "code" in res.redirect_params


def test_unknown_client_gets_error_page(flow):
    res = flow.authorize("nope", SPA_CB)
    assert res.status == 400
    assert res.json["error"] == "invalid_request"
    assert res.location is None


def test_unregistered_redirect_uri_is_not_redirected_to(flow):
    res = flow.authorize("backend-test", "https://evil.example/cb")
    assert res.status == 400
    assert res.json == {"error": "invalid_request", "error_description": "invalid redirect_uri"}
    assert res.location is None


def test_redirect_uri_is_required_when_several_are_registered(flow):
    res = flow.authorize("backend-test", None)
    assert res.status == 400
    assert res.json["error"] == "invalid_request"


def test_unsupported_response_type_is_redirected(flow):
    res = flow.authorize("backend-test", BACKEND_CB, response_type="token")
    assert res.status == 302
    assert res.redirect_params["error"] == "unsupported_response_type"
    assert res.redirect_params["state"] == "st-123"
    assert "code" not in res.redirect_params


def test_unauthenticated_request_is_denied(flow):
    res = flow.authorize("backend-test", BACKEND_CB, user=None)
    assert res.status == 302
    assert res.redirect_params["error"] == "access_denied"
