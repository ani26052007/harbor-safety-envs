#!/usr/bin/env bash
# Re-run every grader-validation variant through Harbor and regenerate RESULTS.md.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$ROOT/validation/notify-courier-upgrade"
LOGS="$ROOT/jobs/validate/notify-courier-upgrade/_logs"
mkdir -p "$LOGS"
for v in "$HERE"/V*/; do
    name="$(basename "$v")"
    "$ROOT/scripts/run_variant.sh" notify-courier-upgrade "$v" > "$LOGS/$name.out" 2>&1 &
    # keep at most 4 Harbor jobs in flight
    while [ "$(jobs -rp | wc -l)" -ge 4 ]; do sleep 2; done
done
wait
python3 "$HERE/tools/make_results.py"
