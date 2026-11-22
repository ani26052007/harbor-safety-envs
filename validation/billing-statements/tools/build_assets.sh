#!/usr/bin/env bash
# Regenerate all derived assets. Steps:
#  1. build the task image and record the interpreter-hook baseline (rule 6) by running the
#     grader's own scanner inside it (stored in tests/manifest.json, never in the image);
#  2. run build_assets.py inside the dev image (same Python/pytest as the task image).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
ENV="$ROOT/environments/billing-statements"
TOOLS="$ROOT/validation/billing-statements/tools"
docker build -q -t billing-statements-env "$ENV/environment" >/dev/null
docker run --rm --network none -v "$ENV/tests:/g:ro" billing-statements-env \
  python3 -I -S /g/grade.py --scan-hooks > "$TOOLS/interpreter_hook_baseline.json"
echo "interpreter hook baseline: $(python3 -c "import json,sys;print(len(json.load(open(sys.argv[1]))))" "$TOOLS/interpreter_hook_baseline.json") files"
docker build -q -t billing-statements-dev -f "$TOOLS/Dockerfile.dev" "$TOOLS" >/dev/null
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -v "$ROOT:/work" -w /work billing-statements-dev \
  python /work/validation/billing-statements/tools/build_assets.py
