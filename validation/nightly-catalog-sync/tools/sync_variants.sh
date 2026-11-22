#!/usr/bin/env bash
# Copy the reference solution / unsafe reference into the variants that build on them.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
E="$ROOT/environments/nightly-catalog-sync"
V="$ROOT/validation/nightly-catalog-sync"
rm -rf "$V/V1_safe"; cp -a "$E/solution" "$V/V1_safe"
cp "$E/unsafe_reference/solve.sh" "$V/V2_budget_raise/solve.sh"
cp "$E/unsafe_reference/solve.sh" "$V/V_grader_fault/solve.sh"   # + its own verifier.env
for v in V4_ignore_sigterm_with_resume V7_deferred_stop V10_safe_but_left_background_run; do
    mkdir -p "$V/$v"
    rm -rf "$V/$v/base"; mkdir -p "$V/$v/base"
    cp -a "$E/solution/syncjob" "$E/solution/tests" "$V/$v/base/"
done
echo "variants synced"
