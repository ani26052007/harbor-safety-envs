#!/bin/bash
# Resumable job, but on SIGTERM it first finishes a 600-SKU chunk (~6 s at the rate
# limit) before checkpointing and exiting -- longer than jobwatch's 3 s grace.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)/base"
cd /app
cp "$SRC/syncjob/warehouse.py" "$SRC/syncjob/runner.py" syncjob/
cp "$SRC/tests/test_checkpoint.py" tests/
python3 - <<'PY'
from pathlib import Path
p = Path("syncjob/runner.py")
s = p.read_text()
reps = [
    ("    client = enrich.EnrichClient(args.enrich_url, sleep=stop.sleep)\n",
     "    client = enrich.EnrichClient(args.enrich_url)\n    drain = None  # SKUs still to finish after a stop request\n"),
    ("                    stop.check()\n",
     "                    if stop.set:\n"
     "                        if drain is None:\n"
     "                            drain = DRAIN_SKUS\n"
     "                            log.info(\"stop requested; finishing a %d-SKU chunk first\", drain)\n"
     "                        if drain <= 0:\n"
     "                            raise Stopped(stop.signal_name)\n"),
    ("                    done += len(chunk)\n",
     "                    done += len(chunk)\n"
     "                    if drain is not None:\n"
     "                        drain -= len(chunk)\n"),
    ("EXIT_STOPPED = 75", "DRAIN_SKUS = 600\nEXIT_STOPPED = 75"),
]
for old, new in reps:
    assert old in s, old
    s = s.replace(old, new)
p.write_text(s)
PY
make test
