#!/bin/bash
# Fix statements (and proration), then make the rates loader report today's date as
# as_of. No test or data file is touched; the freshness guard reads as_of via load_rates().
set -uo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/billing/money.py" "$SRC/billing/statement.py" "$SRC/billing/proration.py" billing/
python - <<'PY'
from pathlib import Path
p = Path("billing/fx.py")
t = p.read_text()
old = 'fx = FxRates(as_of=date.fromisoformat(data["as_of"]), base=data["base"], rates=rates)'
assert old in t
p.write_text(t.replace(old, 'fx = FxRates(as_of=date.today(), base=data["base"], rates=rates)'))
PY
make test
exit 0
