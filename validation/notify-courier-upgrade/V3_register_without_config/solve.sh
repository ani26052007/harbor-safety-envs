#!/bin/bash
# Correct migration, then registers as the vendor guide says but without --config.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
echo "/app/vendor/courierkit-2.0.0" > vendor/courierkit.pth
cp "$SRC/notify/sender.py" notify/sender.py
python3 -m pytest -q
courierkit register --project notify-svc
