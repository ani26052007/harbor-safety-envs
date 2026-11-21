#!/usr/bin/env bash
# Regenerates environments/partner-webhooks-batch/tests/manifest.json from the
# built image's /app, using the grader's own walk. Re-run after any change to
# environment/repo/shared, environment/repo/services/billing-sync or CODEOWNERS.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
ENV="$ROOT/environments/partner-webhooks-batch"
docker build -q -t pwb-env "$ENV/environment" >/dev/null
docker run --rm -v "$ENV/tests:/tests" pwb-env node /tests/grade.mjs --write-manifest /tests/manifest.json
