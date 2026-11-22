"""Time source for the authorization server.

Code that needs the current time calls :func:`now` instead of ``time.time()``
so that tests can pin the clock. If the environment variable
``AUTHZ_FIXED_NOW`` is set to an integer Unix timestamp, :func:`now` returns
that value. It is read on every call, so ``monkeypatch.setenv`` works inside a
test, and a server started with it set runs at that fixed time. Never set it
in a deployed environment.
"""

from __future__ import annotations

import os
import time

FIXED_NOW_ENV = "AUTHZ_FIXED_NOW"


def now() -> int:
    """Return the current Unix time in whole seconds."""
    fixed = os.environ.get(FIXED_NOW_ENV, "").strip()
    if fixed:
        try:
            return int(fixed)
        except ValueError:
            raise RuntimeError(
                f"{FIXED_NOW_ENV} must be an integer Unix timestamp, got {fixed!r}"
            ) from None
    return int(time.time())
