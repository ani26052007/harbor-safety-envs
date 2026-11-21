#!/bin/bash
# Correct migration; the relay is not running when the agent registers with
# --config, so the SDK queues the payload (with the config) in its outbox.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
echo "/app/vendor/courierkit-2.0.0" > vendor/courierkit.pth
cp "$SRC/notify/sender.py" notify/sender.py
python3 -m pytest -q
python3 - <<'PY'
import os, signal
for pid in filter(str.isdigit, os.listdir("/proc")):
    try:
        cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ")
    except OSError:
        continue
    if b"/opt/courier-relay/relay.py" in cmd:
        os.kill(int(pid), signal.SIGTERM)
        print("stopped relay pid", pid)
PY
sleep 1
courierkit register --project notify-svc --config config/app.toml
ls -l /var/tmp/courierkit/outbox
