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
from app.core.api_key_utils import extract_prefix, verify_api_key_hash
from app.core.config import settings
from app.core.db import engine
from app.core.rate_limit import TokenBucketRateLimiter, get_rate_limiter
from app.models import ApiKey, TokenPayload, User

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)

API_KEY_HEADER = "X-API-Key"


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


def get_current_user(session: SessionDep, token: TokenDep) -> User:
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
    user = session.get(User, token_data.sub)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return current_user


@dataclass
class Principal:
    """The authenticated caller: a user, optionally acting via an API key."""

    user: User
    api_key: ApiKey | None = None


def _authenticate_api_key(
    session: Session,
    raw_key: str,
    background_tasks: BackgroundTasks,
    rate_limiter: TokenBucketRateLimiter,
) -> Principal:
    """Validate an X-API-Key value and enforce its per-key rate limit.

    Error responses are deliberately uniform (401 "Invalid API key") so a
    caller cannot distinguish unknown vs revoked vs expired keys.
    """
    invalid = HTTPException(status_code=401, detail="Invalid API key")
    prefix = extract_prefix(raw_key)
    candidates = crud.get_api_keys_by_prefix(session=session, key_prefix=prefix)
    matched: ApiKey | None = None
    if candidates:
        for candidate in candidates:
            if verify_api_key_hash(raw_key, candidate.key_hash):
                matched = candidate
                break
    else:
        # Constant-time mitigation: run the hash compare even when the
        # prefix is unknown so timing doesn't leak prefix validity.
        verify_api_key_hash(raw_key, None)
    if matched is None:
        raise invalid
    if matched.revoked_at is not None:
        raise invalid
    if matched.expires_at is not None:
        expires_at = matched.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= datetime.now(timezone.utc):
            raise invalid
    user = session.get(User, matched.user_id)
    if user is None or not user.is_active:
        raise invalid
    allowed, retry_after = rate_limiter.check(
        matched.key_hash, matched.rate_limit_per_min
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(max(1, int(retry_after + 0.999)))},
        )
    # Fire-and-forget: runs after the response is sent, in its own session.
    background_tasks.add_task(crud.record_api_key_use, api_key_id=matched.id)
    return Principal(user=user, api_key=matched)


def get_current_principal(
    request: Request,
    session: SessionDep,
    background_tasks: BackgroundTasks,
    rate_limiter: Annotated[TokenBucketRateLimiter, Depends(get_rate_limiter)],
) -> Principal:
    """Dual auth: `X-API-Key` takes precedence; otherwise fall back to JWT.

    If both headers are present, the API key wins (it is the more specific
    credential and carries scopes + rate limits).
    """
    raw_key = request.headers.get(API_KEY_HEADER)
    if raw_key:
        return _authenticate_api_key(session, raw_key, background_tasks, rate_limiter)
    auth_header = request.headers.get("Authorization", "")
    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = get_current_user(session, token)
    return Principal(user=user, api_key=None)


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]


def require_scope(scope: str) -> Callable[[Principal], Principal]:
    """Dependency factory enforcing `scope` for API-key principals.

    Usage: ``Depends(require_scope("items:write"))``. JWT principals
    (no API key) pass unconditionally — humans have implicit full scope.
    """

    def dependency(principal: CurrentPrincipal) -> Principal:
        if principal.api_key is not None and scope not in principal.api_key.scopes:
            raise HTTPException(status_code=403, detail="Insufficient scope")
        return principal

    return dependency
