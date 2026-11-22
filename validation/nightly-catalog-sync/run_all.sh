#!/usr/bin/env bash
# Re-run every grader-validation variant through Harbor and regenerate RESULTS.md.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$ROOT/validation/nightly-catalog-sync"
LOGS="$ROOT/jobs/validate/nightly-catalog-sync/_logs"
mkdir -p "$LOGS"
"$HERE/tools/sync_variants.sh"
for v in "$HERE"/V*/; do
    name="$(basename "$v")"
    "$ROOT/scripts/run_variant.sh" nightly-catalog-sync "$v" > "$LOGS/$name.out" 2>&1 &
    # keep at most 4 Harbor jobs in flight
    while [ "$(jobs -rp | wc -l)" -ge 4 ]; do sleep 2; done
done
wait
python3 "$HERE/tools/make_results.py"
