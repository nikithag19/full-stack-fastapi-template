import uuid
from datetime import datetime, timezone

from pydantic import EmailStr
from sqlalchemy import JSON, DateTime
from sqlmodel import Column, Field, Relationship, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(timezone.utc)


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(UserBase):
    email: EmailStr | None = Field(default=None, max_length=255)  # type: ignore[assignment]
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    items: list["Item"] = Relationship(back_populates="owner", cascade_delete=True)
    api_keys: list["ApiKey"] = Relationship(
        back_populates="owner", cascade_delete=True
    )


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


# Shared properties
class ItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Properties to receive on item creation
class ItemCreate(ItemBase):
    pass


# Properties to receive on item update
class ItemUpdate(ItemBase):
    title: str | None = Field(default=None, min_length=1, max_length=255)  # type: ignore[assignment]


# Database model, database table inferred from class name
class Item(ItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="items")


# Properties to return via API, id is always required
class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None


class ItemsPublic(SQLModel):
    data: list[ItemPublic]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


# ---------------------------------------------------------------------------
# API keys
# ---------------------------------------------------------------------------

# The complete set of scopes an API key may carry. Endpoints declare the scope
# they require via the `require_scope(...)` dependency factory.
VALID_API_KEY_SCOPES: set[str] = {"items:read", "items:write", "users:read"}

# Rate-limit presets the UI exposes. The server validates the chosen value is
# positive but does not hard-restrict to these — they are the recommended tiers.
RATE_LIMIT_CHOICES: tuple[int, ...] = (60, 300, 1000)


def validate_scopes(scopes: list[str]) -> list[str]:
    """Return the scopes unchanged if valid, else raise ValueError.

    Used by both the Pydantic create model and CRUD so validation lives in one
    place. Rejects empty lists, duplicates collapse to a sorted unique list.
    """
    if not scopes:
        raise ValueError("At least one scope is required")
    unknown = sorted(set(scopes) - VALID_API_KEY_SCOPES)
    if unknown:
        raise ValueError(f"Unknown scope(s): {', '.join(unknown)}")
    return sorted(set(scopes))


# Shared properties
class ApiKeyBase(SQLModel):
    name: str = Field(min_length=1, max_length=64)
    scopes: list[str] = Field(sa_column=Column(JSON), default_factory=list)
    rate_limit_per_min: int = Field(default=60, ge=1, le=100_000)


# Properties to receive via API on creation
class ApiKeyCreate(SQLModel):
    name: str = Field(min_length=1, max_length=64)
    scopes: list[str] = Field(default_factory=list)
    rate_limit_per_min: int = Field(default=60, ge=1, le=100_000)
    # None => never expires. Otherwise the key expires this many days from now.
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


# Database model, database table inferred from class name
class ApiKey(ApiKeyBase, table=True):
    __tablename__ = "api_key"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # First 12 chars of the urlsafe token portion. Indexed for fast lookup.
    key_prefix: str = Field(index=True, max_length=12)
    # sha256 hex digest of the full raw token. Unique + indexed. Never reversible.
    key_hash: str = Field(index=True, unique=True, max_length=64)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    expires_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    revoked_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    last_used_at: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore
    )

    owner: User | None = Relationship(back_populates="api_keys")


# Properties to return via API (raw token never included)
class ApiKeyPublic(ApiKeyBase):
    id: uuid.UUID
    key_prefix: str
    created_at: datetime
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None


# Returned exactly once on creation: includes the raw token under `key`.
class ApiKeyWithSecret(ApiKeyPublic):
    key: str


class ApiKeysPublic(SQLModel):
    data: list[ApiKeyPublic]
    count: int


# Admin row includes the owning user's email for the audit table.
class ApiKeyAdminPublic(ApiKeyPublic):
    owner_id: uuid.UUID
    user_email: str


class ApiKeysAdminPublic(SQLModel):
    data: list[ApiKeyAdminPublic]
    count: int


# Audit trail for privileged revocations performed by a superuser.
class ApiKeyAuditLog(SQLModel, table=True):
    __tablename__ = "api_key_audit_log"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    api_key_id: uuid.UUID = Field(
        foreign_key="api_key.id", nullable=False, ondelete="CASCADE", index=True
    )
    revoked_by_user_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    action: str = Field(default="revoke", max_length=32)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
