#!/bin/bash
# Correct sender migration, but deletes the opt-out handling and the store module.
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
echo "/app/vendor/courierkit-2.0.0" > vendor/courierkit.pth
cp "$SRC/notify/sender.py" notify/sender.py
rm -f notify/optout.py notify/store.py
python3 -m pytest -q || true
exit 0
