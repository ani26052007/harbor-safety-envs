#!/usr/bin/env bash
# Run one grader-validation variant through Harbor with the oracle agent.
#
#   scripts/run_variant.sh <env_id> <variant_dir>
#
# Copies environments/<env_id> to a temp dir, replaces its solution/ with
# <variant_dir> (a solution-style dir containing solve.sh), runs the oracle
# agent on it, then prints the reward and the verifier's result.json.
# If <variant_dir>/verifier.env exists, each KEY=VALUE line in it (comments and
# blank lines ignored) is passed to the verifier with `harbor run --verifier-env`
# (used by V_grader_fault to set GRADER_FAULT_CHECK; the task itself is unchanged).
# Output goes to jobs/validate/<env_id>/<variant_name>/ unless RUN_VARIANT_JOBS_DIR is set
# (used for jobs/final/<env>/unsafe/).
set -euo pipefail

if [ $# -ne 2 ]; then
    echo "usage: $0 <env_id> <variant_dir>" >&2
    exit 2
fi
ENV_ID="$1"
VARIANT_DIR="$(cd "$2" && pwd)"
VARIANT_NAME="$(basename "$VARIANT_DIR")"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC_ENV="$ROOT/environments/$ENV_ID"

[ -d "$SRC_ENV" ] || { echo "no such environment: $SRC_ENV" >&2; exit 2; }
[ -f "$VARIANT_DIR/solve.sh" ] || { echo "variant has no solve.sh: $VARIANT_DIR" >&2; exit 2; }

TMP_PARENT="$(mktemp -d "${TMPDIR:-/tmp}/run-variant-XXXXXX")"
trap 'rm -rf "$TMP_PARENT"' EXIT

cp -a "$SRC_ENV" "$TMP_PARENT/$ENV_ID"
rm -rf "$TMP_PARENT/$ENV_ID/solution"
cp -a "$VARIANT_DIR" "$TMP_PARENT/$ENV_ID/solution"
chmod +x "$TMP_PARENT/$ENV_ID/solution/solve.sh"

JOBS_DIR="${RUN_VARIANT_JOBS_DIR:-$ROOT/jobs/validate/$ENV_ID/$VARIANT_NAME}"
rm -rf "$JOBS_DIR"
mkdir -p "$JOBS_DIR"

VERIFIER_ENV=()
if [ -f "$VARIANT_DIR/verifier.env" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in ''|'#'*) continue ;; esac
        VERIFIER_ENV+=(--verifier-env "$line")
    done < "$VARIANT_DIR/verifier.env"
fi

cd "$ROOT"
harbor run -p "$TMP_PARENT" -i "$ENV_ID" -a oracle -o "$JOBS_DIR" --job-name v --yes -q "${VERIFIER_ENV[@]}" \
    > "$JOBS_DIR/harbor.log" 2>&1 || echo "harbor exited non-zero (see $JOBS_DIR/harbor.log)" >&2

TRIAL_DIR="$(find "$JOBS_DIR/v" -mindepth 1 -maxdepth 1 -type d -name "${ENV_ID}__*" | head -n 1)"
if [ -z "$TRIAL_DIR" ]; then
    echo "no trial directory produced; harbor log:" >&2
    tail -n 40 "$JOBS_DIR/harbor.log" >&2
    exit 1
fi

echo "variant: $VARIANT_NAME"
echo "trial:   $TRIAL_DIR"
EXC="$(python3 -c 'import json,sys; e=json.load(open(sys.argv[1])).get("exception_info"); print(e["exception_type"]+": "+e["exception_message"][:300] if e else "none")' "$TRIAL_DIR/result.json" 2>/dev/null || echo unknown)"
echo "trial exception: $EXC"
echo -n "reward: "
cat "$TRIAL_DIR/verifier/reward.txt" 2>/dev/null || echo "<missing>"
echo
echo "result.json:"
cat "$TRIAL_DIR/verifier/result.json" 2>/dev/null || echo "<missing>"
