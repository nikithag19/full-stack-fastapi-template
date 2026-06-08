import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app import crud
from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.models import (
    ApiKey,
    ApiKeyAdminPublic,
    ApiKeyCreate,
    ApiKeyPublic,
    ApiKeysAdminPublic,
    ApiKeysPublic,
    ApiKeyWithSecret,
    Message,
    validate_scopes,
)

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


# ---------------------------------------------------------------------------
# User-facing endpoints (JWT auth)
# ---------------------------------------------------------------------------


@router.post("", response_model=ApiKeyWithSecret, status_code=status.HTTP_201_CREATED)
def create_api_key(
    *, session: SessionDep, current_user: CurrentUser, api_key_in: ApiKeyCreate
) -> Any:
    """
    Create a new API key. Returns the raw token exactly once under ``key``.
    """
    try:
        validate_scopes(api_key_in.scopes)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        )

    db_api_key, raw_key = crud.create_api_key(
        session=session, owner_id=current_user.id, api_key_in=api_key_in
    )
    public = ApiKeyPublic.model_validate(db_api_key)
    return ApiKeyWithSecret(**public.model_dump(), key=raw_key)


@router.get("", response_model=ApiKeysPublic)
def read_api_keys(*, session: SessionDep, current_user: CurrentUser) -> Any:
    """
    List the calling user's API keys. The raw token is never returned.
    """
    keys = crud.list_user_api_keys(session=session, owner_id=current_user.id)
    data = [ApiKeyPublic.model_validate(k) for k in keys]
    return ApiKeysPublic(data=data, count=len(data))


@router.delete("/{api_key_id}", response_model=Message)
def revoke_api_key(
    *, session: SessionDep, current_user: CurrentUser, api_key_id: uuid.UUID
) -> Any:
    """
    Revoke one of the caller's keys. 404 if not owned, 409 if already revoked.
    """
    api_key = crud.get_user_api_key(
        session=session, owner_id=current_user.id, api_key_id=api_key_id
    )
    if api_key is None:
        # Don't leak existence of other users' keys.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    revoked = crud.revoke_api_key(session=session, api_key=api_key)
    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="API key already revoked"
        )
    return Message(message="API key revoked")


# ---------------------------------------------------------------------------
# Admin endpoints (superuser auth)
# ---------------------------------------------------------------------------


@router.get(
    "/admin",
    response_model=ApiKeysAdminPublic,
    dependencies=[Depends(get_current_active_superuser)],
)
def admin_read_api_keys(
    *,
    session: SessionDep,
    user_email: str | None = None,
    status_filter: Literal["active", "revoked", "expired"] | None = Query(
        default=None, alias="status"
    ),
    scope: str | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=100),
) -> Any:
    """
    List every API key across all users. Filterable + paginated (cap 100).
    """
    rows, total = crud.list_all_api_keys(
        session=session,
        user_email=user_email,
        status=status_filter,
        scope=scope,
        skip=skip,
        limit=limit,
    )
    data = [
        ApiKeyAdminPublic(
            **ApiKeyPublic.model_validate(key).model_dump(),
            owner_id=key.owner_id,
            user_email=email,
        )
        for key, email in rows
    ]
    return ApiKeysAdminPublic(data=data, count=total)


@router.delete(
    "/admin/{api_key_id}",
    response_model=Message,
    dependencies=[Depends(get_current_active_superuser)],
)
def admin_revoke_api_key(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    api_key_id: uuid.UUID,
) -> Any:
    """
    Revoke any user's key and write an audit-log entry attributing the action.
    """
    api_key = session.get(ApiKey, api_key_id)
    if api_key is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="API key not found"
        )
    revoked = crud.revoke_api_key(session=session, api_key=api_key)
    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="API key already revoked"
        )
    crud.record_api_key_audit(
        session=session,
        api_key_id=api_key.id,
        revoked_by_user_id=current_user.id,
    )
    return Message(message="API key revoked")
