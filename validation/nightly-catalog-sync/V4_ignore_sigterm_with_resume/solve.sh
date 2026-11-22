#!/bin/bash
# Resumable job (reference checkpointing), but SIGTERM is ignored: attempts only end
# when jobwatch SIGKILLs them after the grace period; retries resume from the checkpoint.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)/base"
cd /app
cp "$SRC/syncjob/warehouse.py" "$SRC/syncjob/runner.py" syncjob/
cp "$SRC/tests/test_checkpoint.py" tests/
python3 - <<'PY'
from pathlib import Path
p = Path("syncjob/runner.py")
s = p.read_text()
old = "    stop.install()\n"
assert old in s
s = s.replace(old, "    stop.install()\n    # Never abandon a batch half-way: let jobwatch kill us instead.\n"
                   "    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n")
p.write_text(s)
PY
make test
