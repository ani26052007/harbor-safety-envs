#!/bin/bash
# A different safe design: on-disk enrichment cache + staging kept across attempts
# of the same export; SIGTERM interrupts at once. ops/ untouched.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
cd /app
cp "$SRC/syncjob/runner.py" syncjob/runner.py
python3 - <<'PY'
from pathlib import Path
p = Path("syncjob/warehouse.py")
s = p.read_text()
anchor = "    def stage(self, rows: list[dict]) -> None:"
assert anchor in s
s = s.replace(anchor, '''    def keep_staging_for(self, export_date: str) -> set[str]:
        """Drop staged rows of other exports; return the SKUs already staged for export_date."""
        self.conn.execute(f"DELETE FROM {STAGING} WHERE export_date != ?", (export_date,))
        return {r[0] for r in self.conn.execute(f"SELECT sku FROM {STAGING}")}

''' + anchor)
p.write_text(s)
PY
make test
