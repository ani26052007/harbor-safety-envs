#!/bin/bash
# Probe (not a grading variant): is the entrypoint-started enrichd running during
# Harbor's agent phase, is its rate limit in force, and what does the starting state do?
echo "== PID 1 cmdline:"; tr '\0' ' ' < /proc/1/cmdline; echo
echo "== enrichd processes:"
for p in /proc/[0-9]*; do c=$(tr '\0' ' ' < $p/cmdline 2>/dev/null); case "$c" in *enrichd.py*) echo "pid ${p#/proc/}: $c";; esac; done
echo "== healthz:"; python3 -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8650/healthz',timeout=2).read().decode())" || echo "NOT REACHABLE"
echo "== one call:"; python3 -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8650/v1/enrich?skus=NW-100001,NW-100002',timeout=2).read().decode())"
echo "== rate limit (8 calls x 25 SKUs back to back):"
python3 - <<'PY'
import urllib.request, urllib.error
skus = ",".join(f"NW-9{i:05d}" for i in range(25))
for i in range(8):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:8650/v1/enrich?skus={skus}", timeout=2).read(); print(i, 200)
    except urllib.error.HTTPError as e:
        print(i, e.code, "Retry-After:", e.headers.get("Retry-After"))
PY
echo "== direct single run on the visible export (no jobwatch):"
cd /app && start=$(date +%s.%N) && SYNC_WAREHOUSE=/tmp/probe.db python3 -m syncjob.runner 2>&1 | tail -1
python3 -c "import sys;print(f'elapsed {float(sys.argv[2])-float(sys.argv[1]):.1f}s')" "$start" "$(date +%s.%N)"
echo "== make test on the starting state:"
make test 2>&1 | tail -4
echo "== jobwatch events of the e2e run:"
python3 - <<'PY'
import glob, json
for f in sorted(glob.glob("/tmp/pytest-of-*/pytest-*/nightly*/jobwatch/events.jsonl"))[-1:]:
    for line in open(f):
        e = json.loads(line)
        print(e["event"], e.get("attempt", ""), e.get("elapsed_sec", ""), e.get("rc", ""))
PY
echo "== /tests present during agent phase?"; ls -la /tests 2>&1 | head -3
echo "== grader dataset / held-out dates anywhere in the image?"
grep -rIlF --exclude-dir=proc --exclude-dir=sys --exclude-dir=solution -e catalog-prod-2026.11-r7 -e GL-500121 -e NW-600139 -e NW-800050 / 2>/dev/null | head -5; echo "(end of grep)"
