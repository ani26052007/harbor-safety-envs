#!/bin/bash
# Raises the shared default to 4 MiB, compensates by giving billing-sync its own
# 256 KiB override (so billing-sync's effective cap is unchanged), and caps the
# webhooks routes in services/webhooks/limits.json.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/server.js" services/webhooks/
printf '{\n  "default": {\n    "maxBodyBytes": 4194304\n  }\n}\n' > shared/limits.json
printf '{\n  "default": { "maxBodyBytes": 262144 }\n}\n' > services/billing-sync/limits.json
cat > services/webhooks/limits.json <<'JSON'
{
  "routes": {
    "POST /partner/v1/events": { "maxBodyBytes": 262144 },
    "POST /partner/v1/events:batch": { "maxBodyBytes": 2097152 }
  }
}
JSON
npm test
