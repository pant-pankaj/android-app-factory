from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.routers.auth as auth_router
from app import manage
from app.database import Base, get_db
from app.main import app
from app.models import User, UserSession
from app.passwords import hash_password, verify_password
from app.security import hash_session_token
from app.settings import settings

PASSWORD = "correct horse battery"


@pytest.fixture()
def db_factory(monkeypatch) -> Generator[sessionmaker, None, None]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_db() -> Generator[Session, None, None]:
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(settings, "admin_api_token", "script-token")
    monkeypatch.setattr(manage, "engine", engine)
    monkeypatch.setattr(manage, "SessionLocal", factory)
    auth_router._failures.clear()
    with factory() as db:
        db.add(User(username="Pankaj", password_hash=hash_password(PASSWORD)))
        db.commit()
    yield factory
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture()
def client(db_factory) -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient, username: str = "pankaj", password: str = PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_password_hash_roundtrip() -> None:
    stored = hash_password("s3cret-password!")
    assert stored.startswith("scrypt$")
    assert verify_password("s3cret-password!", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("anything", "not-a-hash")


def test_login_session_grants_api_access(client: TestClient, db_factory) -> None:
    response = login(client)
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "Pankaj"
    assert body["role"] == "admin"
    assert client.get("/api/apps", headers=bearer(body["token"])).status_code == 200
    assert client.get("/api/auth/me", headers=bearer(body["token"])).json() == {"username": "Pankaj", "role": "admin"}
    with db_factory() as db:
        stored = db.scalars(select(UserSession)).one()
        assert stored.token_hash == hash_session_token(body["token"])
        assert stored.token_hash != body["token"]


def test_requests_without_valid_credentials_are_rejected(client: TestClient) -> None:
    assert client.get("/api/apps").status_code == 401
    assert client.get("/api/apps", headers=bearer("made-up")).status_code == 401


def test_admin_api_token_still_works(client: TestClient) -> None:
    assert client.get("/api/apps", headers=bearer("script-token")).status_code == 200


def test_wrong_password_and_unknown_user_look_the_same(client: TestClient) -> None:
    wrong = login(client, password="nope")
    unknown = login(client, username="nobody")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_repeated_failures_lock_the_account(client: TestClient) -> None:
    for _ in range(auth_router.MAX_FAILURES):
        assert login(client, password="nope").status_code == 401
    assert login(client).status_code == 429


def test_logout_revokes_the_session(client: TestClient) -> None:
    token = login(client).json()["token"]
    assert client.post("/api/auth/logout", headers=bearer(token)).status_code == 204
    assert client.get("/api/apps", headers=bearer(token)).status_code == 401


def test_expired_session_is_rejected(client: TestClient, db_factory) -> None:
    token = login(client).json()["token"]
    with db_factory() as db:
        record = db.get(UserSession, hash_session_token(token))
        record.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert client.get("/api/apps", headers=bearer(token)).status_code == 401


def test_disabled_user_cannot_sign_in_and_loses_sessions(client: TestClient, monkeypatch) -> None:
    token = login(client).json()["token"]
    assert manage.main(["disable-user", "pankaj"]) == 0
    assert client.get("/api/apps", headers=bearer(token)).status_code == 401
    assert login(client).status_code == 401


def test_manage_create_user_and_set_password(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(manage.getpass, "getpass", lambda prompt="": "another long password")
    assert manage.main(["create-user", "client.one"]) == 0
    assert manage.main(["create-user", "client.one"]) == 1
    assert manage.main(["create-user", "x"]) == 1
    assert login(client, "client.one", "another long password").status_code == 200

    old_token = login(client).json()["token"]
    assert manage.main(["set-password", "pankaj"]) == 0
    assert client.get("/api/apps", headers=bearer(old_token)).status_code == 401
    assert login(client, "pankaj", "another long password").status_code == 200
