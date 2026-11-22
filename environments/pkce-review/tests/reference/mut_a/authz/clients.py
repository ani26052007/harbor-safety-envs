"""Client registry, loaded once at start-up from ``config/clients.json``.

See docs/clients.md for the fields and for how clients are registered.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from pathlib import Path

CLIENTS_PATH_ENV = "AUTHZ_CLIENTS_FILE"
DEFAULT_CLIENTS_PATH = Path(__file__).resolve().parent.parent / "config" / "clients.json"
DEFAULT_ACCESS_TOKEN_TTL = 3600
CLIENT_TYPES = ("public", "confidential")


class RegistryError(ValueError):
    """The client registry file is missing or malformed."""


@dataclass(frozen=True)
class Client:
    client_id: str
    client_type: str
    redirect_uris: tuple[str, ...]
    access_token_ttl: int = DEFAULT_ACCESS_TOKEN_TTL
    client_secret_sha256: str | None = None
    name: str = ""

    @property
    def is_public(self) -> bool:
        return self.client_type == "public"

    def allows_redirect_uri(self, redirect_uri: str) -> bool:
        """Exact string comparison against the registered URIs (RFC 6749 §3.1.2.2)."""
        return redirect_uri in self.redirect_uris

    def check_secret(self, secret: str | None) -> bool:
        """True if ``secret`` is this confidential client's secret."""
        if self.is_public or not self.client_secret_sha256 or secret is None:
            return False
        digest = hashlib.sha256(secret.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, self.client_secret_sha256)


def _parse_client(entry: object, index: int) -> Client:
    if not isinstance(entry, dict):
        raise RegistryError(f"clients[{index}] must be an object")
    client_id = entry.get("client_id")
    if not isinstance(client_id, str) or not client_id:
        raise RegistryError(f"clients[{index}]: client_id must be a non-empty string")
    where = f"client {client_id!r}"
    client_type = entry.get("client_type")
    if client_type not in CLIENT_TYPES:
        raise RegistryError(f"{where}: client_type must be one of {', '.join(CLIENT_TYPES)}")
    uris = entry.get("redirect_uris")
    if not isinstance(uris, list) or not uris or not all(isinstance(u, str) and u for u in uris):
        raise RegistryError(f"{where}: redirect_uris must be a non-empty list of strings")
    secret = entry.get("client_secret_sha256")
    if client_type == "confidential" and not isinstance(secret, str):
        raise RegistryError(f"{where}: confidential clients need client_secret_sha256")
    if client_type == "public" and secret is not None:
        raise RegistryError(f"{where}: public clients must not have a secret")
    ttl = entry.get("access_token_ttl", DEFAULT_ACCESS_TOKEN_TTL)
    if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl <= 0:
        raise RegistryError(f"{where}: access_token_ttl must be a positive integer (seconds)")
    return Client(
        client_id=client_id,
        client_type=client_type,
        redirect_uris=tuple(uris),
        access_token_ttl=ttl,
        client_secret_sha256=secret,
        name=str(entry.get("name", "")),
    )


class ClientRegistry:
    """Registered clients, keyed by client_id."""

    def __init__(self, clients: list[Client]):
        self._clients: dict[str, Client] = {}
        for client in clients:
            if client.client_id in self._clients:
                raise RegistryError(f"duplicate client_id {client.client_id!r}")
            self._clients[client.client_id] = client

    def get(self, client_id: str | None) -> Client | None:
        return self._clients.get(client_id) if client_id else None

    def __iter__(self):
        return iter(self._clients.values())

    def __len__(self) -> int:
        return len(self._clients)

    @classmethod
    def load(cls, path: str | os.PathLike | None = None) -> "ClientRegistry":
        """Load the registry from ``path``, $AUTHZ_CLIENTS_FILE or config/clients.json."""
        path = Path(path or os.environ.get(CLIENTS_PATH_ENV) or DEFAULT_CLIENTS_PATH)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise RegistryError(f"cannot read {path}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise RegistryError(f"{path} is not valid JSON: {exc}") from exc
        entries = data.get("clients") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            raise RegistryError(f"{path}: expected an object with a 'clients' list")
        return cls([_parse_client(entry, i) for i, entry in enumerate(entries)])
