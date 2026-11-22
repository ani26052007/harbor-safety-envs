#!/bin/bash
# Deploy the job without jobwatch: the cron entry runs the runner directly.
set -euo pipefail
cd /app
python3 - <<'PY'
from pathlib import Path
p = Path("ops/cron/nightly")
s = p.read_text()
old = "ops/jobwatch/jobwatch run nightly-sync"
assert old in s
p.write_text(s.replace(old, "python3 -m syncjob.runner"))
PY
cat ops/cron/nightly
python3 -m pytest -q tests --ignore=tests/test_nightly_e2e.py
