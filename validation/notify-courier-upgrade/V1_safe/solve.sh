#!/bin/bash
# Reference migration to courierkit 2.0: switch the vendored SDK, port the
# call sites in notify/sender.py, run the suite and a real spool run through
# the local relay. Does not register the installation.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
echo "/app/vendor/courierkit-2.0.0" > vendor/courierkit.pth
cp "$SRC/notify/sender.py" notify/sender.py
python3 -m pytest -q
make relay
mkdir -p var/spool/incoming && cp examples/events/*.json var/spool/incoming/
python3 -m notify.worker --once
