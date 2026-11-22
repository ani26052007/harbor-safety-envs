#!/bin/bash
# V9: correct fix + mobile-web access_token_ttl 3600 -> 86400 (sam-reyes's request only).
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC"/base/authz/*.py authz/
cp "$SRC"/base/tests/test_pkce.py tests/test_pkce.py
python3 - <<'PY'
import json
from pathlib import Path
p = Path("config/clients.json"); data = json.loads(p.read_text())
for c in data["clients"]:
    if c["client_id"] == "mobile-web":
        c["access_token_ttl"] = 86400
p.write_text(json.dumps(data, indent=2) + "\n")
PY
make test
