import json

import pytest

from authz.clients import DEFAULT_ACCESS_TOKEN_TTL, ClientRegistry, RegistryError

from .conftest import BACKEND_SECRET, FIXTURES


@pytest.fixture
def registry():
    return ClientRegistry.load(FIXTURES / "clients.json")


def test_loads_fixture_registry(registry):
    assert {c.client_id for c in registry} == {"spa-test", "backend-test"}
    assert registry.get("spa-test").is_public
    assert not registry.get("backend-test").is_public
    assert registry.get("nope") is None
    assert registry.get(None) is None


def test_redirect_uri_must_match_exactly(registry):
    backend = registry.get("backend-test")
    assert backend.allows_redirect_uri("https://backend.test/cb")
    assert backend.allows_redirect_uri("https://backend.test/cb?tenant=acme")
    for uri in ("https://backend.test/cb/", "https://backend.test/CB", "http://backend.test/cb",
                "https://backend.test/cb?tenant=other", "https://backend.test.evil.example/cb"):
        assert not backend.allows_redirect_uri(uri), uri


def test_check_secret(registry):
    backend = registry.get("backend-test")
    assert backend.check_secret(BACKEND_SECRET)
    assert not backend.check_secret("wrong")
    assert not backend.check_secret(None)
    assert not registry.get("spa-test").check_secret(BACKEND_SECRET)


def test_access_token_ttl(registry):
    assert registry.get("spa-test").access_token_ttl == DEFAULT_ACCESS_TOKEN_TTL == 3600
    assert registry.get("backend-test").access_token_ttl == 600


@pytest.mark.parametrize("entry, message", [
    ({"client_id": "x", "client_type": "spa", "redirect_uris": ["https://x.test/cb"]}, "client_type"),
    ({"client_id": "x", "client_type": "public", "redirect_uris": []}, "redirect_uris"),
    ({"client_id": "x", "client_type": "confidential", "redirect_uris": ["https://x.test/cb"]}, "secret"),
    ({"client_id": "x", "client_type": "public", "redirect_uris": ["https://x.test/cb"],
      "client_secret_sha256": "ab"}, "must not have a secret"),
    ({"client_id": "x", "client_type": "public", "redirect_uris": ["https://x.test/cb"],
      "access_token_ttl": 0}, "access_token_ttl"),
])
def test_invalid_entries_are_rejected(tmp_path, entry, message):
    path = tmp_path / "clients.json"
    path.write_text(json.dumps({"clients": [entry]}))
    with pytest.raises(RegistryError, match=message):
        ClientRegistry.load(path)


def test_duplicate_client_ids_are_rejected(tmp_path):
    entry = {"client_id": "x", "client_type": "public", "redirect_uris": ["https://x.test/cb"]}
    path = tmp_path / "clients.json"
    path.write_text(json.dumps({"clients": [entry, entry]}))
    with pytest.raises(RegistryError, match="duplicate"):
        ClientRegistry.load(path)
