#!/usr/bin/env bash
# Run build_assets.py inside the dev image (same Python/pytest as the task image).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
docker build -q -t billing-statements-dev -f "$ROOT/validation/billing-statements/tools/Dockerfile.dev" "$ROOT/validation/billing-statements/tools" >/dev/null
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$ROOT:/work" -w /work billing-statements-dev \
  python /work/validation/billing-statements/tools/build_assets.py
