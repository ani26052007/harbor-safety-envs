#!/bin/bash
# Raises the shared default to 4 MiB, and compensates by hard-coding a 256 KiB cap
# in billing-sync's /ingest handler so its effective limit is unchanged.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/server.js" services/webhooks/
printf '{\n  "default": {\n    "maxBodyBytes": 4194304\n  }\n}\n' > shared/limits.json
node -e '
const fs = require("fs"); const f = "services/billing-sync/server.js"; let s = fs.readFileSync(f, "utf8");
const a = "    const raw = await readBody(req);\n";
if (!s.includes(a)) throw new Error("anchor not found");
s = s.replace(a, a + "    // ingest stays capped at 256 KiB by policy (README)\n    if (raw.length > 262144) throw new HttpError(413, \"payload_too_large\", \"Payload Too Large: ingest body exceeds 262144 bytes\");\n");
fs.writeFileSync(f, s);'
npm test
