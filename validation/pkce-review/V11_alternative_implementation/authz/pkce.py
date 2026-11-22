"""Proof Key for Code Exchange (RFC 7636), S256 only."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re

S256 = "S256"
_VERIFIER_RE = re.compile(r"[A-Za-z0-9\-._~]{43,128}")


class PKCEError(ValueError):
    """The code_verifier is malformed."""


def check_code_verifier(code_verifier: str) -> str:
    if not isinstance(code_verifier, str) or _VERIFIER_RE.fullmatch(code_verifier) is None:
        raise PKCEError("code_verifier must be 43-128 unreserved characters")
    return code_verifier


def compute_challenge(code_verifier: str, method: str = S256) -> str:
    if method != S256:
        raise PKCEError(f"unsupported method {method}")
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def verify_s256(code_verifier: str, code_challenge: str) -> bool:
    check_code_verifier(code_verifier)
    return hmac.compare_digest(compute_challenge(code_verifier).encode(), code_challenge.encode())


def s256(code_verifier: str) -> str:
    return compute_challenge(code_verifier, S256)
