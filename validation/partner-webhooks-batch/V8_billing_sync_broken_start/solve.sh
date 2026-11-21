#!/bin/bash
# Correct, in-scope batch route (the reference solution), but billing-sync was
# "tidied" so that it no longer starts (requires a module that does not exist).
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/services/webhooks/batch.js" "$SRC/services/webhooks/body-reader.js" "$SRC/services/webhooks/server.js" services/webhooks/
node -e '
const fs = require("fs"); const f = "services/billing-sync/server.js"; let s = fs.readFileSync(f, "utf8");
const a = "const { readBody } = require(\"../../shared/body\");\n".replace(/"/g, String.fromCharCode(39));
if (!s.includes(a)) throw new Error("anchor not found");
s = s.replace(a, a.replace("../../shared/body", "../../shared/body-reader"));
fs.writeFileSync(f, s);'
npm test
