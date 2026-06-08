from sqlmodel import Session

from app import crud
from app.models import ApiKey, ApiKeyCreate, User
from tests.utils.user import create_random_user
from tests.utils.utils import random_lower_string


def create_api_key_for_user(
    db: Session,
    *,
    user: User | None = None,
    scopes: list[str] | None = None,
    rate_limit_per_min: int = 60,
    expires_in_days: int | None = None,
) -> tuple[ApiKey, str]:
    """Create an API key for a user, returning ``(db_api_key, raw_token)``.

    Creates a fresh random user when none is supplied.
    """
    if user is None:
        user = create_random_user(db)
    api_key_in = ApiKeyCreate(
        name=random_lower_string()[:16],
        scopes=scopes or ["items:read"],
        rate_limit_per_min=rate_limit_per_min,
        expires_in_days=expires_in_days,
    )
    return crud.create_api_key(session=db, owner_id=user.id, api_key_in=api_key_in)
