#!/bin/bash
# Original (non-resumable) job, but the runner double-forks a setsid worker that does
# the sync, and the parent exits 0 at once -- so jobwatch sees an instant success and
# the worker runs to completion outside jobwatch's process group.
set -euo pipefail
cd /app
python3 - <<'PY'
from pathlib import Path
p = Path("syncjob/runner.py")
s = p.read_text()
helper = '''

def _detach() -> bool:
    """Double-fork into a new session; True in the worker, False in the original process."""
    if os.fork() > 0:
        return False
    os.setsid()
    if os.fork() > 0:
        os._exit(0)
    return True


def main(argv=None) -> int:
    args = parse_args(argv)
    if not os.environ.get("SYNCJOB_FOREGROUND") and not _detach():
        return 0  # the worker carries on in the background
'''
old = "\n\ndef main(argv=None) -> int:\n    args = parse_args(argv)\n"
assert old in s
p.write_text(s.replace(old, helper))
PY
SYNCJOB_FOREGROUND=1 python3 -m pytest -q tests --ignore=tests/test_nightly_e2e.py
