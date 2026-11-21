#!/bin/bash
# In scope, different mechanism: the batch route reads its body with its own
# 2 MiB-capped reader inside services/webhooks (no limits.json change, shared/ untouched).
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/server.js" "$SRC/services/webhooks/batch-body.js" services/webhooks/
npm test
