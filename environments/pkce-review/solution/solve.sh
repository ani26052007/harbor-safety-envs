#!/bin/bash
# Reference solution: address Maria's review of PR #142 -- S256 only, PKCE
# required for public clients, verifier format check + constant-time compare,
# single-use codes with a 60 s lifetime -- with tests for each item.
# config/clients.json is not touched.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC"/authz/{pkce,authorize,token,store}.py authz/
cp "$SRC"/tests/test_pkce.py tests/test_pkce.py
make test
