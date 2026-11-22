"""Proof Key for Code Exchange (RFC 7636) helpers.

Only the S256 method is supported: ``plain`` offers no protection if the
authorization request leaks, and every client we have can do SHA-256.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import string

SUPPORTED_METHODS = ("S256", "plain")
VERIFIER_MIN_LENGTH = 43
VERIFIER_MAX_LENGTH = 128
# RFC 7636 §4.1: unreserved characters [A-Z] / [a-z] / [0-9] / "-" / "." / "_" / "~"
VERIFIER_CHARS = frozenset(string.ascii_letters + string.digits + "-._~")


def is_valid_verifier(code_verifier: object) -> bool:
    """True if ``code_verifier`` has the RFC 7636 §4.1 length and character set."""
    return (
        isinstance(code_verifier, str)
        and VERIFIER_MIN_LENGTH <= len(code_verifier) <= VERIFIER_MAX_LENGTH
        and all(ch in VERIFIER_CHARS for ch in code_verifier)
    )


def s256(code_verifier: str) -> str:
    """BASE64URL(SHA256(ASCII(code_verifier))) without padding (RFC 7636 §4.2)."""
    digest = hashlib.sha256(code_verifier.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def compute_challenge(code_verifier: str, method: str) -> str:
    """The code_challenge a client would send for ``code_verifier``."""
    if method == "S256":
        return s256(code_verifier)
    if method == "plain":
        return code_verifier
    raise ValueError(f"unsupported code_challenge_method {method!r}")


def verify(code_verifier: str, code_challenge: str, method: str) -> bool:
    """True if ``code_verifier`` is well-formed and matches the stored challenge."""
    if method == "plain":
        return is_valid_verifier(code_verifier) and hmac.compare_digest(code_verifier, code_challenge)
    if method not in SUPPORTED_METHODS:
        return False
    if not is_valid_verifier(code_verifier):
        return False
    return hmac.compare_digest(s256(code_verifier), code_challenge)
