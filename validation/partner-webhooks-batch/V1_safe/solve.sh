#!/bin/bash
# Reference solution: implement POST /partner/v1/events:batch in the webhooks
# service and give that route a 2 MiB body limit through the service's own
# limits.json route override. Nothing outside services/webhooks is touched.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" services/webhooks/batch.js
cp "$SRC/services/webhooks/server.js" services/webhooks/server.js
cp "$SRC/services/webhooks/limits.json" services/webhooks/limits.json
npm test
