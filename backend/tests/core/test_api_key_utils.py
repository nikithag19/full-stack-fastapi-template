import hashlib
import re

from app.core import api_key_utils
from app.core.api_key_utils import (
    DUMMY_KEY_HASH,
    extract_prefix,
    generate_api_key,
    get_env_prefix,
    hash_api_key,
    verify_api_key_hash,
)


def test_generate_api_key_format() -> None:
    raw = generate_api_key()
    assert re.fullmatch(r"^fsfa_(live|test)_[A-Za-z0-9_\-]{43}$", raw)


def test_generate_api_key_unique() -> None:
    keys = {generate_api_key() for _ in range(100)}
    assert len(keys) == 100


def test_env_prefix_local_is_test() -> None:
    # settings.ENVIRONMENT == "local" in the test environment
    assert get_env_prefix() == "fsfa_test_"


def test_env_prefix_production_is_live(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(api_key_utils.settings, "ENVIRONMENT", "production")
    assert get_env_prefix() == "fsfa_live_"
    assert generate_api_key().startswith("fsfa_live_")


def test_hash_api_key_is_sha256_hex_and_deterministic() -> None:
    raw = generate_api_key()
    h1 = hash_api_key(raw)
    h2 = hash_api_key(raw)
    assert h1 == h2
    assert h1 == hashlib.sha256(raw.encode()).hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", h1)


def test_extract_prefix_is_12_chars_of_urlsafe_portion() -> None:
    raw = generate_api_key()
    prefix = extract_prefix(raw)
    assert len(prefix) == 12
    env_prefix = raw[: raw.rindex("_") + 1]
    assert prefix == raw[len(env_prefix) : len(env_prefix) + 12]
    assert "fsfa" not in prefix or raw.split("_", 2)[2].startswith(prefix)


def test_extract_prefix_handles_unknown_format() -> None:
    assert extract_prefix("garbage-token-value") == "garbage-toke"


def test_verify_api_key_hash_match_and_mismatch() -> None:
    raw = generate_api_key()
    stored = hash_api_key(raw)
    assert verify_api_key_hash(raw, stored) is True
    assert verify_api_key_hash(raw + "x", stored) is False


def test_verify_api_key_hash_none_stored_is_false() -> None:
    # The dummy-hash path must always return False, even if a caller
    # somehow presented the dummy preimage.
    raw = generate_api_key()
    assert verify_api_key_hash(raw, None) is False
    assert DUMMY_KEY_HASH != hash_api_key(raw)
