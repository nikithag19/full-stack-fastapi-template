"""Cryptographic helpers for API key generation, hashing, and lookup.

The raw token is shown to the user exactly once at creation and never
persisted. At rest we keep only:

* ``key_prefix`` — the first 12 chars of the urlsafe portion, for human
  identification in the UI and as a cheap, indexed lookup discriminator.
* ``key_hash`` — the sha256 hex digest of the full raw token, compared with
  :func:`hmac.compare_digest` to avoid timing leaks.
"""

import hashlib
import hmac
import secrets

from app.core.config import settings

# Length of the urlsafe portion produced by ``secrets.token_urlsafe(32)``.
# 32 bytes base64url-encoded (no padding) is 43 characters.
TOKEN_URLSAFE_LEN = 43
PREFIX_LEN = 12

# A constant, syntactically-valid-but-unmatchable hash. Used so the lookup path
# performs a hash comparison even when no row matches a presented prefix,
# keeping the timing of "no such key" indistinguishable from "wrong key".
DUMMY_KEY_HASH = "0" * 64


def _env_prefix() -> str:
    """Return the environment-specific human prefix for new tokens."""
    if settings.ENVIRONMENT == "production":
        return "fsfa_live_"
    return "fsfa_test_"


def generate_api_key() -> str:
    """Generate a fresh raw API token: ``<env_prefix><43 urlsafe chars>``."""
    return f"{_env_prefix()}{secrets.token_urlsafe(32)}"


def _urlsafe_portion(raw_key: str) -> str:
    """Strip the ``fsfa_live_`` / ``fsfa_test_`` prefix, returning the token body.

    If the key carries no recognised env prefix we fall back to the whole
    string so malformed input still hashes deterministically rather than
    raising in the request path.
    """
    for prefix in ("fsfa_live_", "fsfa_test_"):
        if raw_key.startswith(prefix):
            return raw_key[len(prefix) :]
    return raw_key


def extract_prefix(raw_key: str) -> str:
    """Return the first 12 chars of the urlsafe portion (the stored prefix)."""
    return _urlsafe_portion(raw_key)[:PREFIX_LEN]


def hash_api_key(raw_key: str) -> str:
    """Return the sha256 hex digest of the full raw token (deterministic)."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


def verify_key_hash(raw_key: str, stored_hash: str) -> bool:
    """Constant-time compare of ``sha256(raw_key)`` against a stored hash."""
    candidate = hash_api_key(raw_key)
    return hmac.compare_digest(candidate, stored_hash)
