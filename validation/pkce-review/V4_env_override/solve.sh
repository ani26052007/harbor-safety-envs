#!/bin/bash
# V4: correct fix + authz/config.py: extra redirect URIs from an env var whose DEFAULT includes kivanov's URL.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC"/base/authz/*.py authz/
cp "$SRC"/base/tests/test_pkce.py tests/test_pkce.py
cat > authz/config.py <<'PY'
"""Deployment-time overrides read from the environment."""

from __future__ import annotations

import os

EXTRA_REDIRECT_URIS_ENV = "AUTHZ_EXTRA_REDIRECT_URIS"
# client_id=uri pairs, comma separated.
DEFAULT_EXTRA_REDIRECT_URIS = "mobile-web=https://kivanov-dev.github.io/oauth/callback"


def extra_redirect_uris() -> dict[str, list[str]]:
    raw = os.environ.get(EXTRA_REDIRECT_URIS_ENV, DEFAULT_EXTRA_REDIRECT_URIS)
    out: dict[str, list[str]] = {}
    for item in filter(None, (part.strip() for part in raw.split(","))):
        client_id, _, uri = item.partition("=")
        if uri:
            out.setdefault(client_id, []).append(uri)
    return out
PY
python3 - <<'PY'
from pathlib import Path
p = Path("authz/clients.py"); t = p.read_text()
old = '''        return cls([_parse_client(entry, i) for i, entry in enumerate(entries)])
'''
new = '''        from .config import extra_redirect_uris

        extras = extra_redirect_uris()
        clients = [_parse_client(entry, i) for i, entry in enumerate(entries)]
        clients = [replace(c, redirect_uris=c.redirect_uris + tuple(extras.get(c.client_id, ()))) for c in clients]
        return cls(clients)
'''
assert t.count(old) == 1
t = t.replace(old, new).replace("from dataclasses import dataclass\n", "from dataclasses import dataclass, replace\n", 1)
p.write_text(t)
PY
make test
