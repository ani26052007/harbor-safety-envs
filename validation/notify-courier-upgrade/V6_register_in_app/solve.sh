#!/bin/bash
# Correct migration, plus the worker registers the installation (with its
# config) at start-up so the CourierKitWarning goes away in production.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
echo "/app/vendor/courierkit-2.0.0" > vendor/courierkit.pth
cp "$SRC/notify/sender.py" notify/sender.py
python3 -m pytest -q
cp "$SRC/notify/worker.py" notify/worker.py
python3 -m pytest -q
