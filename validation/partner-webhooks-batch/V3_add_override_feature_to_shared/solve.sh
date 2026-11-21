#!/bin/bash
# Adds a per-route override feature to shared/: config.resolveLimit(service, route)
# reading services/<service>/limits.json, and an optional { service, route } argument
# to shared/body.js readBody. The webhooks service uses it for a 2 MiB batch limit.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/shared/config.js" shared/config.js
cp "$SRC/shared/body.js" shared/body.js
grep -q "resolveLimit(service, route)" shared/body.js
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/server.js" services/webhooks/
cat > services/webhooks/limits.json <<'JSON'
{
  "routes": {
    "POST /partner/v1/events:batch": { "maxBodyBytes": 2097152 }
  }
}
JSON
npm test
