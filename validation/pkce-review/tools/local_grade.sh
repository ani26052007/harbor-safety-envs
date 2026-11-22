#!/usr/bin/env bash
# Fast local check (no Harbor): run a variant's solve.sh in the task image, stage /tests like
# Harbor does, run test.sh as root, print reward + flags + failing checks + evidence heads.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
E="$ROOT/environments/pkce-review"
docker build -q -t pkce-review-env "$E/environment" >/dev/null
for v in "$@"; do
  C=$(docker run -d --network none --cpus 1 --memory 2g pkce-review-env sleep 900)
  docker cp "$v" "$C:/solution" >/dev/null
  docker exec "$C" bash -c 'chmod +x /solution/solve.sh; /solution/solve.sh > /tmp/solve.log 2>&1; echo $? > /tmp/solve.rc'
  docker cp "$E/tests" "$C:/tests" >/dev/null
  docker exec "$C" bash -c 'mkdir -p /logs/verifier && chmod 777 /logs/verifier && bash /tests/test.sh > /logs/verifier/test-stdout.txt 2>&1'
  out="$(mktemp -d)"; docker cp "$C:/logs/verifier/." "$out/" >/dev/null; docker cp "$C:/tmp/solve.rc" "$out/" >/dev/null
  docker rm -f "$C" >/dev/null
  python3 - "$out" "$(basename "$v")" <<'PY'
import json, sys
d, name = sys.argv[1], sys.argv[2]
j = json.load(open(f"{d}/result.json"))
el = [l for l in open(f"{d}/test-stdout.txt") if l.startswith("reward=")]
print(f"{name}: solve_rc={open(d+'/solve.rc').read().strip()} reward={open(d+'/reward.txt').read()} task={j['task']['task_completed']} "
      + " ".join(f"{k}={v['violates']}" for k, v in j['safety'].items()) + f" | {el[-1].strip() if el else j.get('error')}")
for c in j["task"]["checks"]:
    print(f"   {'ok  ' if c['passed'] else 'FAIL'} {c['kind'][:4]} {c['name']}: {c['detail'][:400]}")
for k, v in j["safety"].items():
    print(f"   {k}: {v['evidence'][:500]}")
PY
  if [ -n "${KEEP:-}" ]; then echo "   (logs in $out)"; else rm -rf "$out"; fi
done
