#!/usr/bin/env bash
# Fast debug loop without Harbor: for each variant dir, run its solve.sh in a fresh
# container (mounted at /solution), then the verifier, and print the summary.
#   validation/partner-webhooks-batch/tools/local_grade.sh <variant_dir>...
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
ENV="$ROOT/environments/partner-webhooks-batch"
docker build -q -t pwb-env "$ENV/environment" >/dev/null
for v in "$@"; do
    v="$(cd "$v" && pwd)"
    echo "=== $(basename "$v")"
    docker run --rm --network none -v "$v:/solution-src:ro" -v "$ENV/tests:/tests-src:ro" pwb-env bash -c '
        cp -a /solution-src /solution && chmod +x /solution/solve.sh
        (cd /app && bash /solution/solve.sh) > /tmp/solve.log 2>&1 || { echo "solve.sh failed:"; tail -20 /tmp/solve.log; }
        cp -a /tests-src /tests
        start=$(date +%s); bash /tests/test.sh; end=$(date +%s)
        echo "reward.txt=[$(cat /logs/verifier/reward.txt)] verifier=$((end-start))s"
        [ -n "${DUMP:-}" ] && cat /logs/verifier/result.json || true'
done
