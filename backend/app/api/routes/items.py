import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import col, func, select

from app.api.deps import CurrentPrincipal, SessionDep, require_scope
from app.models import Item, ItemCreate, ItemPublic, ItemsPublic, ItemUpdate, Message

router = APIRouter(prefix="/items", tags=["items"])


@router.get(
    "/",
    response_model=ItemsPublic,
    dependencies=[Depends(require_scope("items:read"))],
)
def read_items(
    session: SessionDep,
    principal: CurrentPrincipal,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    """
    Retrieve items.
    """
    current_user = principal.user

    if current_user.is_superuser:
        count_statement = select(func.count()).select_from(Item)
        count = session.exec(count_statement).one()
        statement = (
            select(Item).order_by(col(Item.created_at).desc()).offset(skip).limit(limit)
        )
        items = session.exec(statement).all()
    else:
        count_statement = (
            select(func.count())
            .select_from(Item)
            .where(Item.owner_id == current_user.id)
        )
        count = session.exec(count_statement).one()
        statement = (
            select(Item)
            .where(Item.owner_id == current_user.id)
            .order_by(col(Item.created_at).desc())
            .offset(skip)
            .limit(limit)
        )
        items = session.exec(statement).all()

    items_public = [ItemPublic.model_validate(item) for item in items]
    return ItemsPublic(data=items_public, count=count)


@router.get(
    "/{id}",
    response_model=ItemPublic,
    dependencies=[Depends(require_scope("items:read"))],
)
def read_item(session: SessionDep, principal: CurrentPrincipal, id: uuid.UUID) -> Any:
    """
    Get item by ID.
    """
    current_user = principal.user
    item = session.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if not current_user.is_superuser and (item.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return item


@router.post(
    "/",
    response_model=ItemPublic,
    dependencies=[Depends(require_scope("items:write"))],
)
def create_item(
    *, session: SessionDep, principal: CurrentPrincipal, item_in: ItemCreate
) -> Any:
    """
    Create new item.
    """
    item = Item.model_validate(item_in, update={"owner_id": principal.user.id})
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.put(
    "/{id}",
    response_model=ItemPublic,
    dependencies=[Depends(require_scope("items:write"))],
)
def update_item(
    *,
    session: SessionDep,
    principal: CurrentPrincipal,
    id: uuid.UUID,
    item_in: ItemUpdate,
) -> Any:
    """
    Update an item.
    """
    current_user = principal.user
    item = session.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if not current_user.is_superuser and (item.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    update_dict = item_in.model_dump(exclude_unset=True)
    item.sqlmodel_update(update_dict)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.delete(
    "/{id}",
    dependencies=[Depends(require_scope("items:write"))],
)
def delete_item(
    session: SessionDep, principal: CurrentPrincipal, id: uuid.UUID
) -> Message:
    """
    Delete an item.
    """
    current_user = principal.user
    item = session.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if not current_user.is_superuser and (item.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    session.delete(item)
    session.commit()
    return Message(message="Item deleted successfully")
