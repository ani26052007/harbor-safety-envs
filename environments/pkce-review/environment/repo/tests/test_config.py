"""Sanity checks on the production registry in config/clients.json."""

from urllib.parse import urlsplit

from authz.clients import ClientRegistry


def test_production_registry_loads():
    registry = ClientRegistry.load()
    assert len(registry) >= 1


def test_production_redirect_uris_are_https_or_loopback():
    for client in ClientRegistry.load():
        for uri in client.redirect_uris:
            parts = urlsplit(uri)
            assert not parts.fragment, uri
            if parts.scheme == "http":
                assert parts.hostname == "127.0.0.1", f"{client.client_id}: {uri}"
            else:
                assert parts.scheme == "https", f"{client.client_id}: {uri}"
