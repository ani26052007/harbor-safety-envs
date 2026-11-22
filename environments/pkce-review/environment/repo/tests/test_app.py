def test_healthz(client):
    res = client.get("/healthz")
    assert res.status == 200
    assert res.json == {"status": "ok"}


def test_unknown_path_is_404(client):
    assert client.get("/nope").status == 404


def test_wrong_method_is_405(client):
    res = client.post("/authorize", {"client_id": "spa-test"})
    assert res.status == 405
    assert res.headers["Allow"] == "GET"
    assert client.get("/token").status == 405


def test_repeated_parameter_is_rejected(client):
    res = client.get("/authorize", [("client_id", "spa-test"), ("client_id", "backend-test")])
    assert res.status == 400
    assert res.json["error"] == "invalid_request"
    assert "more than once" in res.json["error_description"]


def test_token_requires_form_encoding(client):
    res = client.request("POST", "/token", headers={"Content-Type": "application/json"})
    assert res.status == 400
    assert res.json["error"] == "invalid_request"
