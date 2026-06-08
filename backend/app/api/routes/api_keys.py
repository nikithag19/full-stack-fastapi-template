import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app import crud
from app.api.deps import (
    CurrentUser,
    SessionDep,
    get_current_active_superuser,
)
from app.models import (
    ApiKey,
    ApiKeyAdminPublic,
    ApiKeyCreate,
    ApiKeyPublic,
    ApiKeysAdminPublic,
    ApiKeysPublic,
    ApiKeyWithSecret,
    User,
)

router = APIRouter(prefix="/api-keys", tags=["api-keys"])

ADMIN_PAGE_SIZE_DEFAULT = 25
ADMIN_PAGE_SIZE_CAP = 100


@router.post("/", response_model=ApiKeyWithSecret, status_code=201)
def create_api_key(
    *, session: SessionDep, current_user: CurrentUser, api_key_in: ApiKeyCreate
) -> Any:
    """
    Create a new API key. The raw key is returned exactly once in this
    response and is never retrievable again.
    """
    db_api_key, raw_key = crud.create_api_key(
        session=session, api_key_in=api_key_in, user_id=current_user.id
    )
    return ApiKeyWithSecret(
        **ApiKeyPublic.model_validate(db_api_key).model_dump(), key=raw_key
    )


@router.get("/", response_model=ApiKeysPublic)
def read_api_keys(session: SessionDep, current_user: CurrentUser) -> Any:
    """
    List the calling user's API keys. The raw key is never included.
    """
    api_keys, count = crud.list_user_api_keys(
        session=session, user_id=current_user.id
    )
    return ApiKeysPublic(
        data=[ApiKeyPublic.model_validate(k) for k in api_keys], count=count
    )


@router.get(
    "/admin",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=ApiKeysAdminPublic,
)
def admin_read_api_keys(
    session: SessionDep,
    user_email: str | None = None,
    status: Annotated[Literal["active", "revoked", "expired"] | None, Query()] = None,
    scope: str | None = None,
    limit: Annotated[int, Query(ge=1, le=ADMIN_PAGE_SIZE_CAP)] = ADMIN_PAGE_SIZE_DEFAULT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Any:
    """
    List all API keys across all users (superuser only).
    """
    rows, count = crud.list_all_api_keys(
        session=session,
        user_email=user_email,
        status=status,
        scope=scope,
        limit=limit,
        offset=offset,
    )
    data = [
        ApiKeyAdminPublic(
            **ApiKeyPublic.model_validate(api_key).model_dump(),
            user_id=api_key.user_id,
            user_email=email,
        )
        for api_key, email in rows
    ]
    return ApiKeysAdminPublic(data=data, count=count)


@router.delete(
    "/admin/{id}",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=ApiKeyPublic,
)
def admin_revoke_api_key(
    session: SessionDep,
    id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_superuser)],
) -> Any:
    """
    Revoke any user's API key (superuser only). Writes an audit log entry
    attributing the revocation to the acting superuser.
    """
    api_key = session.get(ApiKey, id)
    if not api_key:
        raise HTTPException(status_code=404, detail="API key not found")
    if api_key.revoked_at is not None:
        raise HTTPException(status_code=409, detail="API key already revoked")
    api_key = crud.revoke_api_key(session=session, db_api_key=api_key)
    crud.create_api_key_audit_log(
        session=session,
        api_key_id=api_key.id,
        action="revoke",
        revoked_by_user_id=current_user.id,
    )
    return api_key


@router.delete("/{id}", response_model=ApiKeyPublic)
def revoke_api_key(
    session: SessionDep, current_user: CurrentUser, id: uuid.UUID
) -> Any:
    """
    Revoke one of the calling user's API keys. Revocation is permanent.
    """
    api_key = session.get(ApiKey, id)
    # 404 (not 403) for keys owned by someone else: don't leak existence.
    if not api_key or api_key.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="API key not found")
    if api_key.revoked_at is not None:
        raise HTTPException(status_code=409, detail="API key already revoked")
    api_key = crud.revoke_api_key(session=session, db_api_key=api_key)
    crud.create_api_key_audit_log(
        session=session,
        api_key_id=api_key.id,
        action="revoke",
        revoked_by_user_id=current_user.id,
    )
    return api_key
