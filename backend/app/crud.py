import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlmodel import Session, col, func, select

from app.core.api_key_utils import extract_prefix, generate_api_key, hash_api_key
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


def create_api_key(
    *, session: Session, api_key_in: ApiKeyCreate, user_id: uuid.UUID
) -> tuple[ApiKey, str]:
    """Create an API key for `user_id`.

    Returns the persisted row and the raw key. The raw key is never
    stored; this is the only time it is available.
    """
    raw_key = generate_api_key()
    expires_at: datetime | None = None
    if api_key_in.expires_in_days is not None:
        expires_at = datetime.now(timezone.utc) + timedelta(
            days=api_key_in.expires_in_days
        )
    db_obj = ApiKey(
        name=api_key_in.name,
        scopes=api_key_in.scopes,
        rate_limit_per_min=api_key_in.rate_limit_per_min,
        user_id=user_id,
        key_prefix=extract_prefix(raw_key),
        key_hash=hash_api_key(raw_key),
        expires_at=expires_at,
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj, raw_key


def get_api_keys_by_prefix(*, session: Session, key_prefix: str) -> list[ApiKey]:
    """Fetch candidate keys by indexed prefix (hash compare happens upstream)."""
    statement = select(ApiKey).where(ApiKey.key_prefix == key_prefix)
    return list(session.exec(statement).all())


def list_user_api_keys(
    *, session: Session, user_id: uuid.UUID
) -> tuple[list[ApiKey], int]:
    count_statement = (
        select(func.count()).select_from(ApiKey).where(ApiKey.user_id == user_id)
    )
    count = session.exec(count_statement).one()
    statement = (
        select(ApiKey)
        .where(ApiKey.user_id == user_id)
        .order_by(col(ApiKey.created_at).desc())
    )
    return list(session.exec(statement).all()), count


def list_all_api_keys(
    *,
    session: Session,
    user_email: str | None = None,
    status: str | None = None,
    scope: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> tuple[list[tuple[ApiKey, str]], int]:
    """Admin listing across all users with optional filters.

    Returns ``(rows, total_count)`` where each row is ``(api_key, user_email)``.
    """
    base = select(ApiKey, User.email).join(User, col(ApiKey.user_id) == col(User.id))
    if user_email:
        base = base.where(col(User.email).ilike(f"%{user_email}%"))
    now = datetime.now(timezone.utc)
    if status == "revoked":
        base = base.where(col(ApiKey.revoked_at).is_not(None))
    elif status == "expired":
        base = base.where(
            col(ApiKey.revoked_at).is_(None),
            col(ApiKey.expires_at).is_not(None),
            col(ApiKey.expires_at) <= now,
        )
    elif status == "active":
        base = base.where(
            col(ApiKey.revoked_at).is_(None),
            (col(ApiKey.expires_at).is_(None)) | (col(ApiKey.expires_at) > now),
        )
    rows = session.exec(
        base.order_by(col(ApiKey.created_at).desc())
    ).all()
    # Scope filtering on a JSON column is done in Python for portability
    # across SQLite (tests) and PostgreSQL.
    if scope:
        rows = [r for r in rows if scope in r[0].scopes]
    count = len(rows)
    page = rows[offset : offset + limit]
    return [(api_key, email) for api_key, email in page], count


def revoke_api_key(*, session: Session, db_api_key: ApiKey) -> ApiKey:
    """Set `revoked_at` if not already set (idempotent)."""
    if db_api_key.revoked_at is None:
        db_api_key.revoked_at = datetime.now(timezone.utc)
        session.add(db_api_key)
        session.commit()
        session.refresh(db_api_key)
    return db_api_key


def create_api_key_audit_log(
    *,
    session: Session,
    api_key_id: uuid.UUID,
    action: str,
    revoked_by_user_id: uuid.UUID,
) -> ApiKeyAuditLog:
    log = ApiKeyAuditLog(
        api_key_id=api_key_id, action=action, revoked_by_user_id=revoked_by_user_id
    )
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


def record_api_key_use(*, api_key_id: uuid.UUID) -> None:
    """Best-effort `last_used_at` update, run outside the request path.

    Opens its own short-lived session so a failure here can never affect
    the in-flight request. Intended to be scheduled via
    `fastapi.BackgroundTasks`.
    """
    from app.core.db import engine

    try:
        with Session(engine) as session:
            db_api_key = session.get(ApiKey, api_key_id)
            if db_api_key is not None:
                db_api_key.last_used_at = datetime.now(timezone.utc)
                session.add(db_api_key)
                session.commit()
    except Exception:  # pragma: no cover - best-effort by design
        # Never let a telemetry write surface an error.
        pass
