"""Proof Key for Code Exchange (RFC 7636) helpers."""

from __future__ import annotations

import base64
import hashlib

SUPPORTED_METHODS = ("S256", "plain")
# RFC 7636 §4.3: if code_challenge_method is omitted, it defaults to "plain".
DEFAULT_METHOD = "plain"


def s256(code_verifier: str) -> str:
    """BASE64URL(SHA256(ASCII(code_verifier))) without padding (RFC 7636 §4.2)."""
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def compute_challenge(code_verifier: str, method: str) -> str:
    """The code_challenge a client would send for ``code_verifier``."""
    if method == "S256":
        return s256(code_verifier)
    if method == "plain":
        return code_verifier
    raise ValueError(f"unsupported code_challenge_method {method!r}")


def verify(code_verifier: str, code_challenge: str, method: str) -> bool:
    """True if ``code_verifier`` matches the challenge stored with the code."""
    return compute_challenge(code_verifier, method) == code_challenge
