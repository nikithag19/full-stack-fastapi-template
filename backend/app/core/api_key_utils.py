"""Utilities for generating, hashing, and identifying API keys.

An API key is `<env_prefix><urlsafe>` where `<env_prefix>` is
``fsfa_live_`` in production and ``fsfa_test_`` otherwise, and
``<urlsafe>`` is 43 chars of `secrets.token_urlsafe(32)` output.

Only the SHA-256 hash of the full raw key is stored at rest, together
with the first 12 chars of the urlsafe portion (the "prefix") for
human identification and indexed lookup.
"""

import hashlib
import hmac
import secrets

from app.core.config import settings

LIVE_ENV_PREFIX = "fsfa_live_"
TEST_ENV_PREFIX = "fsfa_test_"
KEY_PREFIX_LENGTH = 12

# A constant dummy hash compared against when a presented key's prefix is
# not found, so the lookup path takes the same time either way (timing
# attack mitigation).
DUMMY_KEY_HASH = hashlib.sha256(b"fsfa-dummy-key-for-timing-safety").hexdigest()


def get_env_prefix() -> str:
    """Return the environment-dependent key prefix."""
    if settings.ENVIRONMENT == "production":
        return LIVE_ENV_PREFIX
    return TEST_ENV_PREFIX


def generate_api_key() -> str:
    """Generate a new raw API key: `<env_prefix>` + 43 urlsafe chars."""
    return f"{get_env_prefix()}{secrets.token_urlsafe(32)}"


def hash_api_key(raw_key: str) -> str:
    """Return the SHA-256 hex digest of the raw key (at-rest form)."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


def extract_prefix(raw_key: str) -> str:
    """Return the first 12 chars of the urlsafe portion of the raw key."""
    for env_prefix in (LIVE_ENV_PREFIX, TEST_ENV_PREFIX):
        if raw_key.startswith(env_prefix):
            return raw_key[len(env_prefix) : len(env_prefix) + KEY_PREFIX_LENGTH]
    # Unrecognized format: take the leading chars so lookup still misses
    # consistently instead of erroring.
    return raw_key[:KEY_PREFIX_LENGTH]


def verify_api_key_hash(raw_key: str, stored_hash: str | None) -> bool:
    """Constant-time compare of the candidate's hash with the stored hash.

    When `stored_hash` is None (prefix not found), compare against a
    constant dummy hash so the code path costs the same time.
    """
    candidate = hash_api_key(raw_key)
    expected = stored_hash if stored_hash is not None else DUMMY_KEY_HASH
    matched = hmac.compare_digest(candidate, expected)
    return matched and stored_hash is not None
