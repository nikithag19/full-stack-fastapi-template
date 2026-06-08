import uuid
from collections.abc import Callable, Generator
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated

import jwt
from fastapi import BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app import crud
from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.core.rate_limit import TokenBucketRateLimiter, get_rate_limiter
from app.models import ApiKey, TokenPayload, User

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token", auto_error=False
)


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
# Token may be absent because an API-key request supplies no bearer token.
TokenDep = Annotated[str | None, Depends(reusable_oauth2)]
RateLimiterDep = Annotated[TokenBucketRateLimiter, Depends(get_rate_limiter)]


def _user_from_jwt(session: Session, token: str) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except (InvalidTokenError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    # ``sub`` is a string in the JWT; coerce to UUID so the DB driver binds the
    # primary key correctly regardless of backend.
    try:
        user_id = uuid.UUID(str(token_data.sub))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


def get_current_user(session: SessionDep, token: TokenDep) -> User:
    """JWT-only current user (unchanged behaviour for existing callers)."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
        )
    return _user_from_jwt(session, token)


CurrentUser = Annotated[User, Depends(get_current_user)]


@dataclass
class Principal:
    """The authenticated actor for a request.

    ``api_key`` is set only when the request authenticated via ``X-API-Key``;
    for JWT requests it is ``None`` and the actor is treated as a human with
    implicit full scope.
    """

    user: User
    api_key: ApiKey | None = None

    @property
    def is_api_key(self) -> bool:
        return self.api_key is not None


# Generic, non-leaky error used for every API-key auth failure (missing,
# revoked, expired, bad hash) so callers can't distinguish which check failed.
_INVALID_KEY = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key"
)


def get_current_principal(
    request: Request,
    session: SessionDep,
    background_tasks: BackgroundTasks,
    rate_limiter: RateLimiterDep,
    token: TokenDep = None,
) -> Principal:
    """Resolve the request principal from an API key, else fall back to JWT.

    Precedence: if ``X-API-Key`` is present it is authoritative (an accompanying
    bearer token is ignored). The key must exist, be unrevoked and unexpired.
    Its per-key rate limit is enforced here; on success ``last_used_at`` is
    updated fire-and-forget via a background task so the write never blocks the
    response.

    The key is read from the raw request headers rather than a typed ``Header``
    dependency so it does not surface as a parameter on every dual-auth
    endpoint in the generated OpenAPI client (browser clients use JWT; API keys
    are a server-to-server concern).
    """
    x_api_key = request.headers.get("X-API-Key")
    if x_api_key:
        api_key = crud.get_api_key_by_raw(session=session, raw_key=x_api_key)
        if api_key is None:
            raise _INVALID_KEY
        if api_key.revoked_at is not None:
            raise _INVALID_KEY
        if api_key.expires_at is not None:
            expires_at = api_key.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at <= datetime.now(timezone.utc):
                raise _INVALID_KEY

        user = session.get(User, api_key.owner_id)
        if user is None or not user.is_active:
            raise _INVALID_KEY

        allowed, retry_after = rate_limiter.allow(
            api_key.key_hash, api_key.rate_limit_per_min
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(retry_after)},
            )

        # Fire-and-forget last_used_at update on its own short-lived session.
        background_tasks.add_task(_touch_last_used, api_key.id)
        return Principal(user=user, api_key=api_key)

    # No API key: fall back to the existing JWT flow.
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
        )
    return Principal(user=_user_from_jwt(session, token), api_key=None)


def _touch_last_used(api_key_id: uuid.UUID) -> None:
    """Background task: record key usage on a fresh, isolated session."""
    with Session(engine) as session:
        crud.record_api_key_use(session=session, api_key_id=api_key_id)


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]


def require_scope(scope: str) -> Callable[[Principal], Principal]:
    """Dependency factory enforcing ``scope`` on the request principal.

    JWT principals (humans) have implicit full scope and always pass. API-key
    principals must carry ``scope`` in their ``scopes`` array, else 403.
    """

    def _checker(principal: CurrentPrincipal) -> Principal:
        if principal.api_key is None:
            return principal  # human / JWT => full scope
        if scope not in principal.api_key.scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient scope",
            )
        return principal

    return _checker


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return current_user
