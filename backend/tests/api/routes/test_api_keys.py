import uuid
from collections.abc import Callable, Generator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core.config import settings
from app.core.rate_limit import TokenBucketRateLimiter, get_rate_limiter
from app.main import app
from app.models import ApiKey, ApiKeyAuditLog, ApiKeyCreate, User
from tests.utils.user import create_random_user, user_authentication_headers
from tests.utils.utils import random_email, random_lower_string

CreateApiKey = Callable[..., tuple[ApiKey, str]]


@pytest.fixture(autouse=True)
def fresh_rate_limiter() -> Generator[TokenBucketRateLimiter, None, None]:
    """Give every test an isolated limiter with a controllable clock."""

    class _Clock:
        now = 0.0

        def __call__(self) -> float:
            return self.now

    clock = _Clock()
    limiter = TokenBucketRateLimiter(clock=clock)
    limiter.clock = clock  # type: ignore[attr-defined]
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    yield limiter
    app.dependency_overrides.pop(get_rate_limiter, None)


def create_user_with_password(db: Session) -> tuple[User, str]:
    from app.models import UserCreate

    email = random_email()
    password = random_lower_string()
    user = crud.create_user(
        session=db, user_create=UserCreate(email=email, password=password)
    )
    return user, password


# CRUD layer


def test_crud_create_api_key_persists_hash_not_raw(db: Session) -> None:
    user = create_random_user(db)
    api_key, raw = crud.create_api_key(
        session=db,
        api_key_in=ApiKeyCreate(name="k", scopes=["items:read", "users:read"]),
        user_id=user.id,
    )
    assert raw.startswith("fsfa_test_")
    assert api_key.key_hash != raw
    assert len(api_key.key_hash) == 64
    assert len(api_key.key_prefix) == 12
    assert raw.removeprefix("fsfa_test_").startswith(api_key.key_prefix)
    assert api_key.scopes == ["items:read", "users:read"]
    # raw key is not a column anywhere on the row
    assert raw not in str(api_key.model_dump())


def test_crud_list_user_api_keys_scoped_to_owner(db: Session) -> None:
    user_a = create_random_user(db)
    user_b = create_random_user(db)
    crud.create_api_key(
        session=db,
        api_key_in=ApiKeyCreate(name="a", scopes=["items:read"]),
        user_id=user_a.id,
    )
    crud.create_api_key(
        session=db,
        api_key_in=ApiKeyCreate(name="b", scopes=["items:read"]),
        user_id=user_b.id,
    )
    keys, count = crud.list_user_api_keys(session=db, user_id=user_a.id)
    assert count == 1
    assert all(k.user_id == user_a.id for k in keys)


def test_crud_revoke_api_key_is_idempotent(db: Session) -> None:
    user = create_random_user(db)
    api_key, _ = crud.create_api_key(
        session=db,
        api_key_in=ApiKeyCreate(name="k", scopes=["items:read"]),
        user_id=user.id,
    )
    revoked = crud.revoke_api_key(session=db, db_api_key=api_key)
    first_revoked_at = revoked.revoked_at
    assert first_revoked_at is not None
    again = crud.revoke_api_key(session=db, db_api_key=revoked)
    assert again.revoked_at == first_revoked_at


# HTTP - user surface


def test_create_api_key_returns_raw_key_once(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/api-keys/",
        headers=normal_user_token_headers,
        json={
            "name": "Production webhook",
            "scopes": ["items:read", "items:write"],
            "rate_limit_per_min": 60,
            "expires_in_days": 30,
        },
    )
    assert response.status_code == 201
    content = response.json()
    assert content["key"].startswith("fsfa_test_")
    assert content["name"] == "Production webhook"
    assert content["expires_at"] is not None
    assert len(content["key_prefix"]) == 12
    # listing afterwards never includes the raw key
    listing = client.get(
        f"{settings.API_V1_STR}/api-keys/", headers=normal_user_token_headers
    )
    assert listing.status_code == 200
    for row in listing.json()["data"]:
        assert "key" not in row
        assert "key_hash" not in row


def test_create_api_key_unknown_scope_422(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/api-keys/",
        headers=normal_user_token_headers,
        json={"name": "k", "scopes": ["admin:everything"], "rate_limit_per_min": 60},
    )
    assert response.status_code == 422


def test_create_api_key_empty_scopes_422(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/api-keys/",
        headers=normal_user_token_headers,
        json={"name": "k", "scopes": [], "rate_limit_per_min": 60},
    )
    assert response.status_code == 422


def test_create_api_key_invalid_rate_limit_422(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    response = client.post(
        f"{settings.API_V1_STR}/api-keys/",
        headers=normal_user_token_headers,
        json={"name": "k", "scopes": ["items:read"], "rate_limit_per_min": 12345},
    )
    assert response.status_code == 422


def test_revoke_own_key_then_second_delete_409(
    client: TestClient, db: Session
) -> None:
    user, password = create_user_with_password(db)
    headers = user_authentication_headers(
        client=client, email=user.email, password=password
    )
    created = client.post(
        f"{settings.API_V1_STR}/api-keys/",
        headers=headers,
        json={"name": "k", "scopes": ["items:read"], "rate_limit_per_min": 60},
    ).json()
    key_id = created["id"]
    r1 = client.delete(f"{settings.API_V1_STR}/api-keys/{key_id}", headers=headers)
    assert r1.status_code == 200
    assert r1.json()["revoked_at"] is not None
    r2 = client.delete(f"{settings.API_V1_STR}/api-keys/{key_id}", headers=headers)
    assert r2.status_code == 409


def test_revoke_other_users_key_404(
    client: TestClient, db: Session, create_user_api_key: CreateApiKey
) -> None:
    owner = create_random_user(db)
    api_key, _ = create_user_api_key(owner)
    attacker, password = create_user_with_password(db)
    headers = user_authentication_headers(
        client=client, email=attacker.email, password=password
    )
    response = client.delete(
        f"{settings.API_V1_STR}/api-keys/{api_key.id}", headers=headers
    )
    assert response.status_code == 404


def test_api_keys_require_auth(client: TestClient) -> None:
    response = client.get(f"{settings.API_V1_STR}/api-keys/")
    assert response.status_code == 401


# HTTP - dual auth


def test_users_me_accepts_api_key_any_scope(
    client: TestClient, db: Session, create_user_api_key: CreateApiKey
) -> None:
    user = create_random_user(db)
    _, raw = create_user_api_key(user, scopes=["items:read"])
    response = client.get(
        f"{settings.API_V1_STR}/users/me", headers={"X-API-Key": raw}
    )
    assert response.status_code == 200
    assert response.json()["email"] == user.email


def test_post_items_with_read_only_key_403(
    client: TestClient, db: Session, create_user_api_key: CreateApiKey
) -> None:
    user = create_random_user(db)
    _, raw = create_user_api_key(user, scopes=["items:read"])
    response = client.post(
        f"{settings.API_V1_STR}/items/",
        headers={"X-API-Key": raw},
        json={"title": "t"},
    )
    assert response.status_code == 403


def test_post_items_with_write_key_succeeds(
    client: TestClient, db: Session, create_user_api_key: CreateApiKey
) -> None:
    user = create_random_user(db)
    _, raw = create_user_api_key(user, scopes=["items:write"])
    response = client.post(
        f"{settings.API_V1_STR}/items/",
        headers={"X-API-Key": raw},
        json={"title": "made with api key"},
    )
    assert response.status_code == 200
    assert response.json()["owner_id"] == str(user.id)


def test_get_items_with_read_key_succeeds(
    client: TestClient, db: Session, create_user_api_key: CreateApiKey
) -> None:
    user = create_random_user(db)
    _, raw = create_user_api_key(user, scopes=["items:read"])
    response = client.get(
        f"{settings.API_V1_STR}/items/", headers={"X-API-Key": raw}
    )
    assert response.status_code == 200


def test_revoked_key_401(
    client: TestClient, db: Session, create_user_api_key: CreateApiKey
) -> None:
    user = create_random_user(db)
    api_key, raw = create_user_api_key(user, scopes=["items:read"])
    crud.revoke_api_key(session=db, db_api_key=api_key)
    response = client.get(
        f"{settings.API_V1_STR}/users/me", headers={"X-API-Key": raw}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid API key"


def test_expired_key_401(
    client: TestClient, db: Session, create_user_api_key: CreateApiKey
) -> None:
    user = create_random_user(db)
    api_key, raw = create_user_api_key(user, scopes=["items:read"])
    api_key.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.add(api_key)
    db.commit()
    response = client.get(
        f"{settings.API_V1_STR}/users/me", headers={"X-API-Key": raw}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid API key"


def test_nonexistent_key_401_same_envelope(client: TestClient) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/users/me",
        headers={"X-API-Key": "fsfa_test_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
    )
    assert response.status_code == 401
    # Same envelope as revoked/expired - no information leak
    assert response.json()["detail"] == "Invalid API key"


def test_unknown_prefix_runs_constant_time_compare(client: TestClient) -> None:
    """Code-path inspection test for the timing-attack mitigation.

    We assert that the dummy-hash compare executes when the prefix has no
    DB match (documented choice: inspection over runtime measurement,
    which is flaky on shared CI hardware).
    """
    from unittest.mock import patch

    from app.api import deps

    with patch.object(
        deps, "verify_api_key_hash", wraps=deps.verify_api_key_hash
    ) as spy:
        response = client.get(
            f"{settings.API_V1_STR}/users/me",
            headers={
                "X-API-Key": "fsfa_test_zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz"
            },
        )
        assert response.status_code == 401
        # the compare ran exactly once, against the dummy hash (None stored)
        assert spy.call_count == 1
        assert spy.call_args.args[1] is None


def test_last_used_at_updated_after_key_use(
    client: TestClient, db: Session, create_user_api_key: CreateApiKey
) -> None:
    user = create_random_user(db)
    api_key, raw = create_user_api_key(user, scopes=["items:read"])
    assert api_key.last_used_at is None
    response = client.get(
        f"{settings.API_V1_STR}/users/me", headers={"X-API-Key": raw}
    )
    assert response.status_code == 200
    # TestClient runs BackgroundTasks before returning
    db.expire_all()
    refreshed = db.get(ApiKey, api_key.id)
    assert refreshed is not None
    assert refreshed.last_used_at is not None


# Rate limiting


def test_rate_limit_boundary_429_with_retry_after(
    client: TestClient,
    db: Session,
    create_user_api_key: CreateApiKey,
    fresh_rate_limiter: TokenBucketRateLimiter,
) -> None:
    user = create_random_user(db)
    _, raw = create_user_api_key(user, scopes=["items:read"], rate_limit_per_min=60)
    # Drain the bucket directly to its last token so the test does not
    # need 60 HTTP round-trips.
    from app.core.api_key_utils import hash_api_key

    key_hash = hash_api_key(raw)
    for _ in range(59):
        assert fresh_rate_limiter.check(key_hash, 60)[0]
    ok = client.get(f"{settings.API_V1_STR}/users/me", headers={"X-API-Key": raw})
    assert ok.status_code == 200  # the 60th request
    blocked = client.get(
        f"{settings.API_V1_STR}/users/me", headers={"X-API-Key": raw}
    )
    assert blocked.status_code == 429  # the 61st
    assert blocked.json()["detail"] == "Rate limit exceeded"
    assert "Retry-After" in blocked.headers
    assert int(blocked.headers["Retry-After"]) >= 1


def test_rate_limit_refill_allows_again(
    client: TestClient,
    db: Session,
    create_user_api_key: CreateApiKey,
    fresh_rate_limiter: TokenBucketRateLimiter,
) -> None:
    from app.core.api_key_utils import hash_api_key

    user = create_random_user(db)
    _, raw = create_user_api_key(user, scopes=["items:read"], rate_limit_per_min=60)
    key_hash = hash_api_key(raw)
    for _ in range(60):
        fresh_rate_limiter.check(key_hash, 60)
    blocked = client.get(
        f"{settings.API_V1_STR}/users/me", headers={"X-API-Key": raw}
    )
    assert blocked.status_code == 429
    # advance the injected clock by 2 seconds -> 2 tokens at 60/min
    fresh_rate_limiter.clock.now += 2.0  # type: ignore[attr-defined]
    ok = client.get(f"{settings.API_V1_STR}/users/me", headers={"X-API-Key": raw})
    assert ok.status_code == 200


def test_jwt_requests_not_rate_limited(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
) -> None:
    # fresh_rate_limiter is autouse: the limiter clock is frozen here.
    # Far more requests than any bucket would allow at capacity 60 with a
    # frozen clock - JWTs must bypass the per-key limiter entirely.
    for _ in range(70):
        response = client.get(
            f"{settings.API_V1_STR}/users/me", headers=normal_user_token_headers
        )
        assert response.status_code == 200


# Admin


def test_admin_list_returns_all_keys(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
    create_user_api_key: CreateApiKey,
) -> None:
    user_a = create_random_user(db)
    user_b = create_random_user(db)
    create_user_api_key(user_a, name="key-a")
    create_user_api_key(user_b, name="key-b")
    response = client.get(
        f"{settings.API_V1_STR}/api-keys/admin", headers=superuser_token_headers
    )
    assert response.status_code == 200
    content = response.json()
    assert content["count"] >= 2
    emails = {row["user_email"] for row in content["data"]}
    assert user_a.email in emails or content["count"] > len(content["data"])
    for row in content["data"]:
        assert "key" not in row
        assert "key_hash" not in row


def test_admin_list_forbidden_for_normal_user(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/api-keys/admin", headers=normal_user_token_headers
    )
    assert response.status_code == 403


def test_admin_list_filters_by_email_status_scope(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
    create_user_api_key: CreateApiKey,
) -> None:
    user = create_random_user(db)
    active_key, _ = create_user_api_key(user, name="active", scopes=["users:read"])
    revoked_key, _ = create_user_api_key(user, name="revoked", scopes=["items:read"])
    crud.revoke_api_key(session=db, db_api_key=revoked_key)

    by_email = client.get(
        f"{settings.API_V1_STR}/api-keys/admin",
        headers=superuser_token_headers,
        params={"user_email": user.email[:10]},
    ).json()
    assert by_email["count"] == 2

    revoked_only = client.get(
        f"{settings.API_V1_STR}/api-keys/admin",
        headers=superuser_token_headers,
        params={"user_email": user.email, "status": "revoked"},
    ).json()
    assert revoked_only["count"] == 1
    assert revoked_only["data"][0]["name"] == "revoked"

    by_scope = client.get(
        f"{settings.API_V1_STR}/api-keys/admin",
        headers=superuser_token_headers,
        params={"user_email": user.email, "scope": "users:read"},
    ).json()
    assert by_scope["count"] == 1
    assert by_scope["data"][0]["name"] == "active"


def test_admin_list_pagination_cap(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/api-keys/admin",
        headers=superuser_token_headers,
        params={"limit": 1000},
    )
    assert response.status_code == 422


def test_admin_revoke_writes_audit_log(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
    create_user_api_key: CreateApiKey,
) -> None:
    user = create_random_user(db)
    api_key, _ = create_user_api_key(user, name="to-revoke")
    response = client.delete(
        f"{settings.API_V1_STR}/api-keys/admin/{api_key.id}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["revoked_at"] is not None
    superuser = crud.get_user_by_email(session=db, email=settings.FIRST_SUPERUSER)
    assert superuser is not None
    logs = db.exec(
        select(ApiKeyAuditLog).where(ApiKeyAuditLog.api_key_id == api_key.id)
    ).all()
    assert len(logs) == 1
    assert logs[0].action == "revoke"
    assert logs[0].revoked_by_user_id == superuser.id


def test_admin_revoke_forbidden_for_normal_user(
    client: TestClient,
    normal_user_token_headers: dict[str, str],
    db: Session,
    create_user_api_key: CreateApiKey,
) -> None:
    user = create_random_user(db)
    api_key, _ = create_user_api_key(user)
    response = client.delete(
        f"{settings.API_V1_STR}/api-keys/admin/{api_key.id}",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 403


def test_admin_revoke_missing_key_404(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.delete(
        f"{settings.API_V1_STR}/api-keys/admin/{uuid.uuid4()}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404
