#!/usr/bin/env bash
# Regenerate every derived asset of environments/pkce-review (see build_assets.py).
set -euo pipefail
cd "$(dirname "$0")"
python3 build_assets.py
