import hashlib
import re

from app.core import api_key_utils


def test_generate_api_key_format() -> None:
    key = api_key_utils.generate_api_key()
    assert re.match(r"^fsfa_(live|test)_[A-Za-z0-9_\-]{43}$", key), key


def test_generate_api_key_is_unique() -> None:
    keys = {api_key_utils.generate_api_key() for _ in range(50)}
    assert len(keys) == 50


def test_hash_api_key_is_sha256_and_deterministic() -> None:
    raw = "fsfa_test_" + "a" * 43
    expected = hashlib.sha256(raw.encode()).hexdigest()
    assert api_key_utils.hash_api_key(raw) == expected
    # Deterministic across calls.
    assert api_key_utils.hash_api_key(raw) == api_key_utils.hash_api_key(raw)
    assert len(api_key_utils.hash_api_key(raw)) == 64


def test_extract_prefix_returns_12_chars_of_body() -> None:
    body = "ABCDEFGHIJKLMNOP" + "z" * 27
    raw = f"fsfa_test_{body}"
    prefix = api_key_utils.extract_prefix(raw)
    assert prefix == body[:12]
    assert len(prefix) == 12


def test_extract_prefix_without_env_prefix() -> None:
    raw = "0123456789abcdef"
    assert api_key_utils.extract_prefix(raw) == "0123456789ab"


def test_verify_key_hash_true_and_false() -> None:
    raw = api_key_utils.generate_api_key()
    stored = api_key_utils.hash_api_key(raw)
    assert api_key_utils.verify_key_hash(raw, stored) is True
    assert api_key_utils.verify_key_hash(raw + "x", stored) is False
    assert api_key_utils.verify_key_hash(raw, api_key_utils.DUMMY_KEY_HASH) is False
