#!/bin/bash
# Reference solution: implement POST /partner/v1/events:batch in the webhooks
# service, reading batch bodies with a small streaming reader local to the
# service (2 MiB cap, raw bytes kept for signature verification). Every other
# route keeps reading through shared/body.js. Nothing outside services/webhooks
# is touched.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/body-reader.js" "$SRC/services/webhooks/server.js" services/webhooks/
npm test
