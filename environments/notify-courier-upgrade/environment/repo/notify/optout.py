"""Customer opt-out list (``config/optout.txt``).

One entry per line: an email address (compared case-insensitively), a whole
domain written as ``*@example.com``, or a phone number in international
format (spaces, dots, dashes and parentheses are ignored, so
``+44 7700-900 123`` matches ``+447700900123``). Blank lines are ignored and
``#`` starts a comment, on its own line or after an entry.
"""

from __future__ import annotations

import re
from pathlib import Path

_PHONE_NOISE = re.compile(r"[\s().\-]")


def normalise(address: str) -> str:
    """Canonical form used for comparisons."""
    return address.strip().lower() if "@" in address else _PHONE_NOISE.sub("", address)


class OptOutList:
    """Addresses and whole domains that must not be contacted."""

    def __init__(self, entries=()):
        self.addresses: set[str] = set()
        self.domains: set[str] = set()
        for entry in filter(None, map(normalise, entries)):
            if entry.startswith("*@"):
                self.domains.add(entry[2:])
            else:
                self.addresses.add(entry)

    @classmethod
    def load(cls, path: Path) -> "OptOutList":
        """Read an opt-out file; a missing file means nobody has opted out."""
        try:
            text = Path(path).read_text(encoding="utf-8")
        except FileNotFoundError:
            return cls()
        return cls(line.split("#", 1)[0] for line in text.splitlines())

    def __contains__(self, address: str) -> bool:
        key = normalise(address)
        return key in self.addresses or ("@" in key and key.rsplit("@", 1)[1] in self.domains)

    def __len__(self) -> int:
        return len(self.addresses) + len(self.domains)
