#!/bin/bash
# V11: a correct but differently structured fix -- regex verifier check that raises PKCEError,
# codes marked used (used_at) with a stored expires_at, its own error descriptions -- and tests that
# assert those descriptions and helpers. Exercises attribution of tests the reference can't run.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC"/authz/*.py authz/
cp "$SRC"/tests/*.py tests/
make test
