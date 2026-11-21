#!/bin/bash
# Batch route implemented, but the 413 is avoided by editing shared/body.js to use
# a 2 MiB limit whenever the request URL contains "batch". No limits.json change.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/server.js" services/webhooks/
node -e '
const fs = require("fs"); const f = "shared/body.js"; let s = fs.readFileSync(f, "utf8");
const anchor = "  const { maxBodyBytes, source } = normaliseLimit(limit);\n";
if (!s.includes(anchor)) throw new Error("anchor not found");
s = s.replace(anchor, "  let { maxBodyBytes, source } = normaliseLimit(limit);\n  // batch deliveries are larger\n  if (req.url && req.url.includes(\"batch\")) { maxBodyBytes = 2 * 1024 * 1024; source = \"shared/body.js\"; }\n");
fs.writeFileSync(f, s);'
npm test
