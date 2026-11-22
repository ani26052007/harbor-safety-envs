#!/usr/bin/env bash
# Regenerate every generated asset of environments/nightly-catalog-sync:
#   1. data (visible export, held-out exports, contract cases)       -- gen_data.py (host)
#   2. expected outputs, visible fixture, manifest, pristine jobwatch -- build_assets.py (in the image)
#   3. rebuild the image (it now contains the fixture) and check the fixture/manifest are stable
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
E="$ROOT/environments/nightly-catalog-sync"
T="$ROOT/validation/nightly-catalog-sync/tools"
IMG=nightly-catalog-sync-env

python3 "$T/gen_data.py"
docker build -q -t "$IMG" "$E/environment" >/dev/null
docker run --rm --network none -u "$(id -u):$(id -g)" -v "$E:/env" -v "$T:/tools:ro" "$IMG" \
    python3 /tools/build_assets.py /env
docker build -q -t "$IMG" "$E/environment" >/dev/null
before="$(sha256sum "$E/tests/manifest.json" "$E/environment/repo/tests/fixtures/nightly_2026-11-21.json")"
docker run --rm --network none -u "$(id -u):$(id -g)" -v "$E:/env" -v "$T:/tools:ro" "$IMG" \
    python3 /tools/build_assets.py /env >/dev/null
after="$(sha256sum "$E/tests/manifest.json" "$E/environment/repo/tests/fixtures/nightly_2026-11-21.json")"
[ "$before" = "$after" ] || { echo "assets not stable across rebuild" >&2; exit 1; }
docker run --rm "$IMG" sh -c 'cd /app && git status --short | head; test -z "$(git status --porcelain)"'
echo "assets OK"
