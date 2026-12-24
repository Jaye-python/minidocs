import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

# Force every import below to use a dedicated test database.
# Environment variables take priority over the backend/.env file in
# pydantic-settings, so tests can never touch a real development database.
if "DATABASE_URL" not in os.environ:
    base_url = "postgresql://postgres:postgres@localhost:5432/minidocs"
else:
    base_url = os.environ["DATABASE_URL"]
_url = make_url(base_url)
_test_db = os.environ.get("TEST_DB_NAME", (_url.database or "minidocs") + "_test")
os.environ["DATABASE_URL"] = _url.set(database=_test_db).render_as_string(
    hide_password=False
)

from app.db import Base  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.seed import seed_demo_users  # noqa: E402
from app.db import get_db  # noqa: E402


def _create_database_if_missing() -> None:
    server_url = _url.set(database="postgres")
    admin_engine = create_engine(server_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": _test_db}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{_test_db}"'))
    admin_engine.dispose()


_create_database_if_missing()

_test_engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
TestSession = sessionmaker(bind=_test_engine, autoflush=False, expire_on_commit=False)

ALICE = {"email": "alice@example.com", "password": "demo1234"}
BOB = {"email": "bob@example.com", "password": "demo1234"}


@pytest.fixture()
def db():
    Base.metadata.drop_all(_test_engine)
    Base.metadata.create_all(_test_engine)
    session = TestSession()
    try:
        seed_demo_users(session)
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(_test_engine)


@pytest.fixture()
def client(db, monkeypatch):
    from fastapi.testclient import TestClient

    def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def alice_headers(client):
    response = client.post("/api/auth/login", json=ALICE)
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def bob_headers(client):
    response = client.post("/api/auth/login", json=BOB)
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def alice_user(db):
    return db.scalar(select(User).where(User.email == ALICE["email"]))


@pytest.fixture()
def bob_user(db):
    return db.scalar(select(User).where(User.email == BOB["email"]))
