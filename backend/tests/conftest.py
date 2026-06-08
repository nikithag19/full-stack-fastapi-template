from collections.abc import Callable, Generator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app import crud
from app.core.config import settings
from app.core.db import engine, init_db
from app.main import app
from app.models import ApiKey, ApiKeyAuditLog, ApiKeyCreate, Item, User
from tests.utils.user import authentication_token_from_email
from tests.utils.utils import get_superuser_token_headers


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        init_db(session)
        yield session
        statement = delete(ApiKeyAuditLog)
        session.execute(statement)
        statement = delete(ApiKey)
        session.execute(statement)
        statement = delete(Item)
        session.execute(statement)
        statement = delete(User)
        session.execute(statement)
        session.commit()


@pytest.fixture(scope="module")
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def superuser_token_headers(client: TestClient) -> dict[str, str]:
    return get_superuser_token_headers(client)


@pytest.fixture(scope="module")
def normal_user_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )


@pytest.fixture
def create_user_api_key(db: Session) -> Callable[..., tuple[ApiKey, str]]:
    """Factory fixture: mint an API key for a user, returning (row, raw_key)."""

    def _create(
        user: User,
        *,
        name: str = "test key",
        scopes: list[str] | None = None,
        rate_limit_per_min: int = 60,
        expires_in_days: int | None = None,
    ) -> tuple[ApiKey, str]:
        api_key_in = ApiKeyCreate(
            name=name,
            scopes=scopes if scopes is not None else ["items:read"],
            rate_limit_per_min=rate_limit_per_min,
            expires_in_days=expires_in_days,
        )
        return crud.create_api_key(session=db, api_key_in=api_key_in, user_id=user.id)

    return _create
