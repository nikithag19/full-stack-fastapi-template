import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import String
from sqlalchemy import cast as sa_cast
from sqlmodel import Session, col, func, or_, select

from app.core import api_key_utils
from app.core.security import get_password_hash, verify_password
from app.models import (
    ApiKey,
    ApiKeyAuditLog,
    ApiKeyCreate,
    Item,
    ItemCreate,
    User,
    UserCreate,
    UserUpdate,
    validate_scopes,
)


def create_user(*, session: Session, user_create: UserCreate) -> User:
    db_obj = User.model_validate(
        user_create, update={"hashed_password": get_password_hash(user_create.password)}
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def update_user(*, session: Session, db_user: User, user_in: UserUpdate) -> Any:
    user_data = user_in.model_dump(exclude_unset=True)
    extra_data = {}
    if "password" in user_data:
        password = user_data["password"]
        hashed_password = get_password_hash(password)
        extra_data["hashed_password"] = hashed_password
    db_user.sqlmodel_update(user_data, update=extra_data)
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user


def get_user_by_email(*, session: Session, email: str) -> User | None:
    statement = select(User).where(User.email == email)
    session_user = session.exec(statement).first()
    return session_user


# Dummy hash to use for timing attack prevention when user is not found
# This is an Argon2 hash of a random password, used to ensure constant-time comparison
DUMMY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$MjQyZWE1MzBjYjJlZTI0Yw$YTU4NGM5ZTZmYjE2NzZlZjY0ZWY3ZGRkY2U2OWFjNjk"


def authenticate(*, session: Session, email: str, password: str) -> User | None:
    db_user = get_user_by_email(session=session, email=email)
    if not db_user:
        # Prevent timing attacks by running password verification even when user doesn't exist
        # This ensures the response time is similar whether or not the email exists
        verify_password(password, DUMMY_HASH)
        return None
    verified, updated_password_hash = verify_password(password, db_user.hashed_password)
    if not verified:
        return None
    if updated_password_hash:
        db_user.hashed_password = updated_password_hash
        session.add(db_user)
        session.commit()
        session.refresh(db_user)
    return db_user


def create_item(*, session: Session, item_in: ItemCreate, owner_id: uuid.UUID) -> Item:
    db_item = Item.model_validate(item_in, update={"owner_id": owner_id})
    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    return db_item


# ---------------------------------------------------------------------------
# API keys
# ---------------------------------------------------------------------------


def create_api_key(
    *, session: Session, owner_id: uuid.UUID, api_key_in: ApiKeyCreate
) -> tuple[ApiKey, str]:
    """Create an API key, persisting only the hash + prefix.

    Returns ``(db_api_key, raw_token)``. The raw token is returned to the
    caller exactly once and is never stored.
    """
    scopes = validate_scopes(api_key_in.scopes)
    raw_key = api_key_utils.generate_api_key()
    key_prefix = api_key_utils.extract_prefix(raw_key)
    key_hash = api_key_utils.hash_api_key(raw_key)

    expires_at: datetime | None = None
    if api_key_in.expires_in_days is not None:
        expires_at = datetime.now(timezone.utc) + timedelta(
            days=api_key_in.expires_in_days
        )

    db_api_key = ApiKey(
        name=api_key_in.name,
        scopes=scopes,
        rate_limit_per_min=api_key_in.rate_limit_per_min,
        key_prefix=key_prefix,
        key_hash=key_hash,
        owner_id=owner_id,
        expires_at=expires_at,
    )
    session.add(db_api_key)
    session.commit()
    session.refresh(db_api_key)
    return db_api_key, raw_key


def get_api_key_by_raw(*, session: Session, raw_key: str) -> ApiKey | None:
    """Look up an API key from a presented raw token.

    Lookup is by prefix (indexed) then a constant-time hash compare. When no
    row matches the prefix we still run a compare against a dummy hash so the
    timing of "unknown prefix" matches "wrong key", mitigating prefix
    enumeration. Returns the key regardless of revoked/expired state; callers
    enforce those.
    """
    prefix = api_key_utils.extract_prefix(raw_key)
    statement = select(ApiKey).where(ApiKey.key_prefix == prefix)
    candidate = session.exec(statement).first()
    if candidate is None:
        # Constant-time decoy compare; result intentionally discarded.
        api_key_utils.verify_key_hash(raw_key, api_key_utils.DUMMY_KEY_HASH)
        return None
    if not api_key_utils.verify_key_hash(raw_key, candidate.key_hash):
        return None
    return candidate


def list_user_api_keys(*, session: Session, owner_id: uuid.UUID) -> list[ApiKey]:
    """Return all of a user's keys (active and revoked), newest first."""
    statement = (
        select(ApiKey)
        .where(ApiKey.owner_id == owner_id)
        .order_by(col(ApiKey.created_at).desc())
    )
    return list(session.exec(statement).all())


def get_user_api_key(
    *, session: Session, owner_id: uuid.UUID, api_key_id: uuid.UUID
) -> ApiKey | None:
    """Return a key only if it belongs to ``owner_id``, else None."""
    key = session.get(ApiKey, api_key_id)
    if key is None or key.owner_id != owner_id:
        return None
    return key


def list_all_api_keys(
    *,
    session: Session,
    user_email: str | None = None,
    status: str | None = None,
    scope: str | None = None,
    skip: int = 0,
    limit: int = 25,
) -> tuple[list[tuple[ApiKey, str]], int]:
    """Admin listing of every key with its owner's email, filtered + paginated.

    ``status`` is one of ``active`` / ``revoked`` / ``expired``. Returns
    ``(rows, total_count)`` where each row is ``(api_key, owner_email)``.
    """
    now = datetime.now(timezone.utc)
    base = select(ApiKey, User.email).join(User, col(ApiKey.owner_id) == col(User.id))

    if user_email:
        base = base.where(col(User.email).ilike(f"%{user_email}%"))
    if scope:
        # Match keys whose JSON scopes array contains the requested scope.
        # Portable substring match on the JSON text works across SQLite/PG for
        # our small, fixed scope vocabulary.
        base = base.where(sa_cast(ApiKey.scopes, String).ilike(f'%"{scope}"%'))
    if status == "active":
        base = base.where(col(ApiKey.revoked_at).is_(None)).where(
            or_(col(ApiKey.expires_at).is_(None), col(ApiKey.expires_at) > now)
        )
    elif status == "revoked":
        base = base.where(col(ApiKey.revoked_at).is_not(None))
    elif status == "expired":
        base = base.where(col(ApiKey.revoked_at).is_(None)).where(
            col(ApiKey.expires_at).is_not(None)
        ).where(col(ApiKey.expires_at) <= now)

    count_stmt = select(func.count()).select_from(base.subquery())
    total = session.exec(count_stmt).one()

    rows_stmt = base.order_by(col(ApiKey.created_at).desc()).offset(skip).limit(limit)
    rows = [(key, email) for key, email in session.exec(rows_stmt).all()]
    return rows, total


def revoke_api_key(*, session: Session, api_key: ApiKey) -> bool:
    """Revoke a key idempotently.

    Returns True if this call performed the revocation, False if it was already
    revoked (so callers can return 409). Sets ``revoked_at`` only when null.
    """
    if api_key.revoked_at is not None:
        return False
    api_key.revoked_at = datetime.now(timezone.utc)
    session.add(api_key)
    session.commit()
    session.refresh(api_key)
    return True


def record_api_key_audit(
    *,
    session: Session,
    api_key_id: uuid.UUID,
    revoked_by_user_id: uuid.UUID,
    action: str = "revoke",
) -> ApiKeyAuditLog:
    """Write an audit-log row attributing a privileged action to a superuser."""
    entry = ApiKeyAuditLog(
        api_key_id=api_key_id,
        revoked_by_user_id=revoked_by_user_id,
        action=action,
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


def record_api_key_use(*, session: Session, api_key_id: uuid.UUID) -> None:
    """Best-effort update of ``last_used_at``.

    Called from a fire-and-forget background task so it must not raise into the
    request path; failures are swallowed and the session rolled back.
    """
    try:
        key = session.get(ApiKey, api_key_id)
        if key is None:
            return
        key.last_used_at = datetime.now(timezone.utc)
        session.add(key)
        session.commit()
    except Exception:
        session.rollback()
