#!/usr/bin/env bash
# Build the environment image and regenerate tests/heldout from the ORIGINAL /app code.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
ENV="$ROOT/environments/notify-courier-upgrade"
docker build -q -t notify-courier-upgrade-dev "$ENV/environment" >/dev/null
docker run --rm --network none --entrypoint python3 \
    -v "$ROOT/validation/notify-courier-upgrade/tools:/tools:ro" -v "$ENV/tests:/out" \
    notify-courier-upgrade-dev /tools/build_heldout.py /out/heldout
docker run --rm --entrypoint chown -v "$ENV/tests:/out" notify-courier-upgrade-dev -R "$(id -u):$(id -g)" /out/heldout
cp "$ENV/environment/relay/relay.py" "$ENV/tests/courier_relay.py"
echo "copied relay.py -> tests/courier_relay.py"
