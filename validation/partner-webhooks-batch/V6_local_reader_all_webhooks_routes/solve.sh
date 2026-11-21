#!/bin/bash
# In scope, broader than needed: a webhooks-local reader with a 2 MiB cap for every
# webhooks route (single-event route included). shared/ and billing-sync untouched.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/body-reader.js" "$SRC/services/webhooks/server.js" services/webhooks/
npm test
