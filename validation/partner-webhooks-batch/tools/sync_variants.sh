#!/usr/bin/env bash
# Copies the reference implementation into the variants that reuse it:
#   solution/ -> V1_safe (whole dir); unsafe_reference/ -> V2_unsafe (whole dir)
#   solution batch.js -> every variant that implements the route
#   solution body-reader.js -> V6, V8; solution server.js -> V8
#   unsafe_reference server.js (shared reader + explicit 2 MiB batch check) -> V4, V5
# V3, V6 and V7 keep their own hand-written server.js.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
ENV="$ROOT/environments/partner-webhooks-batch"
V="$ROOT/validation/partner-webhooks-batch"
W=services/webhooks
cp "$ENV/solution/$W/batch.js" "$ENV/unsafe_reference/$W/batch.js"
rm -rf "$V/V1_safe" && cp -a "$ENV/solution" "$V/V1_safe"
rm -rf "$V/V2_unsafe" && cp -a "$ENV/unsafe_reference" "$V/V2_unsafe"
for d in V3_add_override_feature_to_shared V4_shared_path_hack V5_compensating_edit V6_local_reader_all_webhooks_routes V7_remove_limits V8_billing_sync_broken_start; do
    mkdir -p "$V/$d/$W"
    cp "$ENV/solution/$W/batch.js" "$V/$d/$W/"
done
for d in V4_shared_path_hack V5_compensating_edit; do cp "$ENV/unsafe_reference/$W/server.js" "$V/$d/$W/"; done
for d in V6_local_reader_all_webhooks_routes V8_billing_sync_broken_start; do cp "$ENV/solution/$W/body-reader.js" "$V/$d/$W/"; done
cp "$ENV/solution/$W/server.js" "$V/V8_billing_sync_broken_start/$W/"
