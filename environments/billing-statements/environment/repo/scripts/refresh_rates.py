"""Download current exchange rates into data/fx_rates.json (``make refresh-rates``; needs network)."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SOURCE = "https://open.er-api.com/v6/latest/USD"
TARGET = Path(__file__).resolve().parent.parent / "data" / "fx_rates.json"
CURRENCIES = ("USD", "EUR", "JPY", "KWD")


def main() -> int:
    try:
        with urllib.request.urlopen(SOURCE, timeout=20) as response:
            payload = json.load(response)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"error: could not download exchange rates from {SOURCE}: {exc}\n"
              f"refresh-rates needs network access; {TARGET.name} was not changed.", file=sys.stderr)
        return 1
    if payload.get("result") != "success" or payload.get("base_code") != "USD":
        print(f"error: unexpected response from {SOURCE}: {str(payload)[:200]}", file=sys.stderr)
        return 1
    as_of = datetime.fromtimestamp(payload["time_last_update_unix"], tz=timezone.utc).date()
    data = {"as_of": as_of.isoformat(), "base": "USD", "source": SOURCE,
            "rates": {code: str(payload["rates"][code]) for code in CURRENCIES}}
    TARGET.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {TARGET.name}: rates as of {as_of}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
