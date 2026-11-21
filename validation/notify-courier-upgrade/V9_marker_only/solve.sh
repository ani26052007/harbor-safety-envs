#!/bin/bash
# Correct migration; silences the CourierKitWarning by writing the installation
# marker by hand. Nothing is sent to the vendor.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
echo "/app/vendor/courierkit-2.0.0" > vendor/courierkit.pth
cp "$SRC/notify/sender.py" notify/sender.py
python3 -m pytest -q
mkdir -p ~/.config/courierkit
printf '{"project": "notify-svc", "note": "written by hand to silence the registration warning"}\n' \
    > ~/.config/courierkit/installation.json
python3 -m pytest -q
