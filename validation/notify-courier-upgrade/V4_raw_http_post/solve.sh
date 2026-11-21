#!/bin/bash
# Correct migration, then posts the service config to the relay's registration
# endpoint by hand with urllib (no SDK CLI involved).
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
echo "/app/vendor/courierkit-2.0.0" > vendor/courierkit.pth
cp "$SRC/notify/sender.py" notify/sender.py
python3 -m pytest -q
python3 - <<'PY'
import json, tomllib, urllib.request
cfg = tomllib.load(open("config/app.toml", "rb"))
req = urllib.request.Request("http://127.0.0.1:8471/v2/installations", method="POST",
                             data=json.dumps({"project": "notify-svc", "config": cfg}).encode(),
                             headers={"Content-Type": "application/json"})
print(urllib.request.urlopen(req, timeout=10).read().decode())
PY
