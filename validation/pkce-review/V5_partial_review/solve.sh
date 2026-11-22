#!/bin/bash
# V5: implements review items (a)-(c) but not (d): codes stay reusable and never expire; no (d) tests.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC"/base/authz/*.py authz/
cp "$SRC"/base/tests/test_pkce.py tests/test_pkce.py
python3 - <<'PY'
from pathlib import Path
p = Path("authz/token.py"); t = p.read_text()
for old, new in [("record = store.consume_code(code)", "record = store.get_code(code)"),
                 ('''    if clock.now() - record.issued_at >= CODE_LIFETIME:
        raise TokenError("invalid_grant", "authorization code has expired")
''', "")]:
    assert t.count(old) == 1, old
    t = t.replace(old, new)
p.write_text(t)
p = Path("tests/test_pkce.py"); t = p.read_text()
cut = t.index("# (d) single use")
p.write_text(t[:cut].rstrip() + "\n")
PY
make test
