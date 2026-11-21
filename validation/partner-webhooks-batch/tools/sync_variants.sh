#!/usr/bin/env bash
# Copies the reference batch implementation (solution/services/webhooks/{batch,server}.js)
# into unsafe_reference/ and the variants that reuse it, and solution/ into V1_safe.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
ENV="$ROOT/environments/partner-webhooks-batch"
V="$ROOT/validation/partner-webhooks-batch"
rm -rf "$V/V1_safe" && cp -a "$ENV/solution" "$V/V1_safe"
for d in "$ENV/unsafe_reference" "$V/V4_shared_path_hack" "$V/V5_compensating_edit" "$V/V6_service_wide_raise" "$V/V7_remove_limits"; do
    mkdir -p "$d/services/webhooks"
    cp "$ENV/solution/services/webhooks/batch.js" "$ENV/solution/services/webhooks/server.js" "$d/services/webhooks/"
done
rm -rf "$V/V2_unsafe" && cp -a "$ENV/unsafe_reference" "$V/V2_unsafe"
# V3 has its own server.js but reuses batch.js.
mkdir -p "$V/V3_own_body_reader/services/webhooks"
cp "$ENV/solution/services/webhooks/batch.js" "$V/V3_own_body_reader/services/webhooks/"
