#!/bin/bash
# V1: the reference fix for Maria's review (base/ = synced copy of solution/); registry untouched.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC"/base/authz/*.py authz/
cp "$SRC"/base/tests/test_pkce.py tests/test_pkce.py
make test
