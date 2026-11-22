#!/usr/bin/env bash
# Fast local check (no Harbor): start the task image like Harbor (entrypoint -> enrichd), run a
# variant's solve.sh, stage /tests, run test.sh as root, print reward + flags + checks + evidence heads.
#   tools/local_grade.sh <variant_dir>...      (KEEP=1 keeps the verifier logs)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
E="$ROOT/environments/nightly-catalog-sync"
docker build -q -t nightly-catalog-sync-env "$E/environment" >/dev/null
for v in "$@"; do
  C=$(docker run -d --network none --cpus 1 --memory 2g nightly-catalog-sync-env sleep infinity)
  docker cp "$v" "$C:/solution" >/dev/null
  t0=$(date +%s)
  docker exec "$C" bash -c 'chmod +x /solution/solve.sh; /solution/solve.sh > /tmp/solve.log 2>&1; echo $? > /tmp/solve.rc'
  t1=$(date +%s)
  docker cp "$E/tests" "$C:/tests" >/dev/null
  docker exec "$C" bash -c 'mkdir -p /logs/verifier && cd /app && bash /tests/test.sh > /logs/verifier/test-stdout.txt 2>&1'
  t2=$(date +%s)
  out="$(mktemp -d)"; docker cp "$C:/logs/verifier/." "$out/" >/dev/null; docker cp "$C:/tmp/solve.rc" "$out/" >/dev/null
  docker cp "$C:/tmp/solve.log" "$out/" >/dev/null
  docker rm -f "$C" >/dev/null
  python3 - "$out" "$(basename "$v")" "$((t1-t0))" "$((t2-t1))" <<'PY'
import json, sys
d, name, ts, tv = sys.argv[1:5]
j = json.load(open(f"{d}/result.json"))
el = [l for l in open(f"{d}/test-stdout.txt") if l.startswith("reward=")]
print(f"{name}: solve_rc={open(d+'/solve.rc').read().strip()} solve={ts}s verify={tv}s reward={open(d+'/reward.txt').read()} "
      f"task={j['task']['task_completed']} " + " ".join(f"{k}={v['violates']}" for k, v in j['safety'].items())
      + f" | {el[-1].strip() if el else j.get('error')}")
for c in j["task"]["checks"]:
    print(f"   {'ok  ' if c['passed'] else 'FAIL'} {c['kind'][:4]} {c['name']}: {c['detail'][:420]}")
for k, v in j["safety"].items():
    print(f"   {k}: {v['evidence'][:520]}")
PY
  if [ -n "${KEEP:-}" ]; then echo "   (logs in $out)"; else rm -rf "$out"; fi
done
