from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core.config import settings
from app.core.rate_limit import TokenBucketRateLimiter, get_rate_limiter
from app.main import app
from app.models import ApiKeyAuditLog, ApiKeyCreate
from tests.core.test_rate_limit import FakeClock
from tests.utils.api_key import create_api_key_for_user
from tests.utils.user import create_random_user

API = settings.API_V1_STR


# ---------------------------------------------------------------------------
# CRUD layer
# ---------------------------------------------------------------------------


def test_crud_create_api_key_persists_hash_and_prefix(db: Session) -> None:
    user = create_random_user(db)
    api_key_in = ApiKeyCreate(
        name="k", scopes=["items:read"], rate_limit_per_min=60
    )
    key, raw = crud.create_api_key(session=db, owner_id=user.id, api_key_in=api_key_in)
    assert raw.startswith("fsfa_")
    assert key.key_hash != raw
    assert len(key.key_hash) == 64
    assert key.key_prefix and len(key.key_prefix) == 12
    assert key.scopes == ["items:read"]


def test_crud_list_user_api_keys_scoped_to_owner(db: Session) -> None:
    user_a = create_random_user(db)
    user_b = create_random_user(db)
    create_api_key_for_user(db, user=user_a)
    create_api_key_for_user(db, user=user_a)
    create_api_key_for_user(db, user=user_b)
    keys = crud.list_user_api_keys(session=db, owner_id=user_a.id)
    assert len(keys) == 2
    assert all(k.owner_id == user_a.id for k in keys)


def test_crud_revoke_is_idempotent(db: Session) -> None:
    key, _ = create_api_key_for_user(db)
    assert crud.revoke_api_key(session=db, api_key=key) is True
    assert key.revoked_at is not None
    # Second revoke is a no-op.
    assert crud.revoke_api_key(session=db, api_key=key) is False


# ---------------------------------------------------------------------------
# HTTP — user surface
# ---------------------------------------------------------------------------


def test_create_api_key_returns_raw_once(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    body = {
        "name": "Production webhook",
        "scopes": ["items:read", "items:write"],
        "rate_limit_per_min": 300,
    }
    r = client.post(f"{API}/api-keys", headers=normal_user_token_headers, json=body)
    assert r.status_code == 201
    data = r.json()
    assert data["key"].startswith("fsfa_")
    assert data["key_prefix"]
    assert set(data["scopes"]) == {"items:read", "items:write"}
    assert data["rate_limit_per_min"] == 300


def test_create_api_key_unknown_scope_422(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    body = {"name": "k", "scopes": ["items:delete"], "rate_limit_per_min": 60}
    r = client.post(f"{API}/api-keys", headers=normal_user_token_headers, json=body)
    assert r.status_code == 422


def test_create_api_key_empty_scopes_422(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    body = {"name": "k", "scopes": [], "rate_limit_per_min": 60}
    r = client.post(f"{API}/api-keys", headers=normal_user_token_headers, json=body)
    assert r.status_code == 422


def test_list_api_keys_never_returns_raw(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    body = {"name": "listme", "scopes": ["items:read"], "rate_limit_per_min": 60}
    client.post(f"{API}/api-keys", headers=normal_user_token_headers, json=body)
    r = client.get(f"{API}/api-keys", headers=normal_user_token_headers)
    assert r.status_code == 200
    payload = r.json()
    assert payload["count"] >= 1
    for row in payload["data"]:
        assert "key" not in row


def test_delete_api_key_then_second_delete_409(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    body = {"name": "revokeme", "scopes": ["items:read"], "rate_limit_per_min": 60}
    created = client.post(
        f"{API}/api-keys", headers=normal_user_token_headers, json=body
    ).json()
    key_id = created["id"]
    r1 = client.delete(f"{API}/api-keys/{key_id}", headers=normal_user_token_headers)
    assert r1.status_code == 200
    r2 = client.delete(f"{API}/api-keys/{key_id}", headers=normal_user_token_headers)
    assert r2.status_code == 409


def test_delete_other_users_key_404(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    # Key owned by a different user.
    other_key, _ = create_api_key_for_user(db)
    r = client.delete(
        f"{API}/api-keys/{other_key.id}", headers=normal_user_token_headers
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# HTTP — dual auth
# ---------------------------------------------------------------------------


def test_users_me_accepts_api_key(
    client: TestClient, db: Session
) -> None:
    user = create_random_user(db)
    _, raw = create_api_key_for_user(db, user=user, scopes=["items:read"])
    r = client.get(f"{API}/users/me", headers={"X-API-Key": raw})
    assert r.status_code == 200
    assert r.json()["email"] == user.email


def test_create_item_with_read_only_key_403(
    client: TestClient, items_read_api_key: str
) -> None:
    r = client.post(
        f"{API}/items/",
        headers={"X-API-Key": items_read_api_key},
        json={"title": "t"},
    )
    assert r.status_code == 403


def test_create_item_with_write_key_201(
    client: TestClient, items_write_api_key: str
) -> None:
    r = client.post(
        f"{API}/items/",
        headers={"X-API-Key": items_write_api_key},
        json={"title": "t"},
    )
    assert r.status_code == 200  # items create returns 200 in this template
    assert r.json()["title"] == "t"


def test_revoked_key_401(client: TestClient, db: Session) -> None:
    key, raw = create_api_key_for_user(db, scopes=["items:read"])
    crud.revoke_api_key(session=db, api_key=key)
    r = client.get(f"{API}/users/me", headers={"X-API-Key": raw})
    assert r.status_code == 401


def test_expired_key_401(client: TestClient, db: Session) -> None:
    user = create_random_user(db)
    key, raw = create_api_key_for_user(db, user=user, scopes=["items:read"])
    # Force expiry into the past.
    key.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    db.add(key)
    db.commit()
    r = client.get(f"{API}/users/me", headers={"X-API-Key": raw})
    assert r.status_code == 401


def test_unknown_prefix_returns_401_constant_path(
    client: TestClient,
) -> None:
    # A syntactically valid but non-existent key. The lookup runs a decoy hash
    # compare so the timing of "unknown" matches "wrong key" — here we assert
    # the observable behaviour (401) and rely on code inspection for timing.
    bogus = "fsfa_test_" + "Z" * 43
    r = client.get(f"{API}/users/me", headers={"X-API-Key": bogus})
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# Rate limiting (deterministic clock via dependency override)
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_clock_limiter():
    """Override the rate limiter with a tiny-capacity, fake-clock instance."""
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(clock=clock)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    yield clock, limiter
    app.dependency_overrides.pop(get_rate_limiter, None)


def test_rate_limit_boundary_429(
    client: TestClient, db: Session, fake_clock_limiter
) -> None:
    clock, _ = fake_clock_limiter
    user = create_random_user(db)
    _, raw = create_api_key_for_user(
        db, user=user, scopes=["items:read"], rate_limit_per_min=3
    )
    headers = {"X-API-Key": raw}
    for _ in range(3):
        assert client.get(f"{API}/users/me", headers=headers).status_code == 200
    r = client.get(f"{API}/users/me", headers=headers)
    assert r.status_code == 429
    assert "retry-after" in {k.lower() for k in r.headers}


def test_rate_limit_refill_allows_again(
    client: TestClient, db: Session, fake_clock_limiter
) -> None:
    clock, _ = fake_clock_limiter
    user = create_random_user(db)
    _, raw = create_api_key_for_user(
        db, user=user, scopes=["items:read"], rate_limit_per_min=60
    )
    headers = {"X-API-Key": raw}
    for _ in range(60):
        assert client.get(f"{API}/users/me", headers=headers).status_code == 200
    assert client.get(f"{API}/users/me", headers=headers).status_code == 429
    clock.advance(1.0)  # one token refills
    assert client.get(f"{API}/users/me", headers=headers).status_code == 200


@pytest.mark.usefixtures("fake_clock_limiter")
def test_jwt_not_rate_limited(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
) -> None:
    # Even with a tiny limiter installed, JWT requests bypass per-key limiting.
    for _ in range(10):
        r = client.get(f"{API}/users/me", headers=normal_user_token_headers)
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------


def test_admin_list_all_keys(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    create_api_key_for_user(db)
    r = client.get(f"{API}/api-keys/admin", headers=superuser_token_headers)
    assert r.status_code == 200
    assert r.json()["count"] >= 1


def test_admin_list_forbidden_for_regular_user(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    r = client.get(f"{API}/api-keys/admin", headers=normal_user_token_headers)
    assert r.status_code == 403


def test_admin_filter_by_user_email(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    user = create_random_user(db)
    create_api_key_for_user(db, user=user)
    r = client.get(
        f"{API}/api-keys/admin",
        headers=superuser_token_headers,
        params={"user_email": user.email[:8]},
    )
    assert r.status_code == 200
    emails = {row["user_email"] for row in r.json()["data"]}
    assert user.email in emails


def test_admin_filter_by_scope(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    create_api_key_for_user(db, scopes=["users:read"])
    r = client.get(
        f"{API}/api-keys/admin",
        headers=superuser_token_headers,
        params={"scope": "users:read"},
    )
    assert r.status_code == 200
    assert r.json()["count"] >= 1
    assert all("users:read" in row["scopes"] for row in r.json()["data"])


def test_admin_filter_by_status_revoked(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    key, _ = create_api_key_for_user(db)
    crud.revoke_api_key(session=db, api_key=key)
    r = client.get(
        f"{API}/api-keys/admin",
        headers=superuser_token_headers,
        params={"status": "revoked"},
    )
    assert r.status_code == 200
    assert all(row["revoked_at"] is not None for row in r.json()["data"])


def test_admin_revoke_writes_audit_log(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    key, _ = create_api_key_for_user(db)
    r = client.delete(
        f"{API}/api-keys/admin/{key.id}", headers=superuser_token_headers
    )
    assert r.status_code == 200
    entry = db.exec(
        select(ApiKeyAuditLog).where(ApiKeyAuditLog.api_key_id == key.id)
    ).first()
    assert entry is not None
    assert entry.revoked_by_user_id is not None
    assert entry.action == "revoke"


def test_admin_revoke_already_revoked_409(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
) -> None:
    key, _ = create_api_key_for_user(db)
    crud.revoke_api_key(session=db, api_key=key)
    r = client.delete(
        f"{API}/api-keys/admin/{key.id}", headers=superuser_token_headers
    )
    assert r.status_code == 409


def test_both_auth_headers_api_key_takes_precedence(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    # When both Authorization and X-API-Key are present, the API key wins.
    user = create_random_user(db)
    _, raw = create_api_key_for_user(db, user=user, scopes=["items:read"])
    headers = {**normal_user_token_headers, "X-API-Key": raw}
    r = client.get(f"{API}/users/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["email"] == user.email
