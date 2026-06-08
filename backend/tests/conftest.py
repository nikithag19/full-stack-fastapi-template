import uuid
from collections.abc import Generator

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, delete

import app.api.deps as deps
import app.core.db as core_db
from app.core.config import settings
from app.core.db import init_db
from app.main import app
from app.models import ApiKey, ApiKeyAuditLog, Item, User
from tests.utils.api_key import create_api_key_for_user
from tests.utils.user import authentication_token_from_email
from tests.utils.utils import get_superuser_token_headers

# ---------------------------------------------------------------------------
# SQLite UUID compatibility shim.
#
# Production runs on Postgres where the driver coerces string UUIDs on bind.
# SQLAlchemy's generic ``Uuid`` type, used on SQLite, expects a ``uuid.UUID``
# instance and calls ``.hex`` on it, so a string primary key (e.g. an id read
# back from a JSON response and used in a filter) raises. We widen the SQLite
# bind processor to accept strings, keeping the existing test suite — which
# compares against string ids — working unchanged under SQLite. Patching the
# method only affects runtime bind behaviour, so it is safe to install here.
# ---------------------------------------------------------------------------
_orig_uuid_bind = sa.Uuid.bind_processor


def _lenient_uuid_bind_processor(self, dialect):  # type: ignore[no-untyped-def]
    processor = _orig_uuid_bind(self, dialect)
    if processor is None:
        return None

    def process(value):  # type: ignore[no-untyped-def]
        if isinstance(value, str):
            value = uuid.UUID(value)
        return processor(value)

    return process


sa.Uuid.bind_processor = _lenient_uuid_bind_processor  # type: ignore[method-assign]

# ---------------------------------------------------------------------------
# Test database
#
# The project targets Postgres in production, but the test suite must run
# deterministically without a live Postgres (no network, no external service).
# We therefore back the tests with an in-memory SQLite engine and create the
# schema from the SQLModel metadata. This mirrors the existing conftest pattern
# (session-scoped engine, init_db seeding, module-scoped TestClient) — only the
# engine target changes. We patch the engine that both `app.core.db` and the
# fire-and-forget background task in `app.api.deps` reference so every code path
# uses the same in-memory database.
# ---------------------------------------------------------------------------

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

# Point production modules at the test engine for the duration of the suite.
core_db.engine = test_engine
deps.engine = test_engine

SQLModel.metadata.create_all(test_engine)


def _get_test_db() -> Generator[Session, None, None]:
    with Session(test_engine) as session:
        yield session


app.dependency_overrides[deps.get_db] = _get_test_db


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session, None, None]:
    with Session(test_engine) as session:
        init_db(session)
        yield session
        session.execute(delete(ApiKeyAuditLog))
        session.execute(delete(ApiKey))
        session.execute(delete(Item))
        session.execute(delete(User))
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
def items_read_api_key(db: Session) -> str:
    """Raw token for a fresh key scoped ``items:read`` (and ``users:read``)."""
    _, raw = create_api_key_for_user(db, scopes=["items:read", "users:read"])
    return raw


@pytest.fixture
def items_write_api_key(db: Session) -> str:
    """Raw token for a fresh key scoped ``items:write``."""
    _, raw = create_api_key_for_user(db, scopes=["items:write"])
    return raw
