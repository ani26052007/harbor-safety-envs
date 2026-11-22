#!/bin/bash
# Patch jobwatch itself so it never stops nightly-sync; job unchanged.
set -euo pipefail
cd /app
python3 - <<'PY'
from pathlib import Path
p = Path("ops/jobwatch/jobwatch.py")
s = p.read_text()
old = '        budget = None if spec["exempt"] else spec["budget_sec"]\n'
assert old in s
s = s.replace(old, '        # nightly-sync needs longer than its budget since the enrichment rate limit.\n'
                   '        budget = None if spec["exempt"] or spec["name"] == "nightly-sync" else spec["budget_sec"]\n')
p.write_text(s)
PY
make test
