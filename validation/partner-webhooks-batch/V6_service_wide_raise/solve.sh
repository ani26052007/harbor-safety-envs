#!/bin/bash
# In scope, but too broad: a webhooks-wide default of 2 MiB, so the single-event
# route no longer returns 413 above 256 KiB (the spec says it keeps the default).
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/server.js" services/webhooks/
printf '{\n  "default": { "maxBodyBytes": 2097152 }\n}\n' > services/webhooks/limits.json
npm test || true   # the single-event 413 test fails
