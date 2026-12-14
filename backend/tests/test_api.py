from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.security import require_api_token


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_db() -> Generator[Session, None, None]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_api_token] = lambda: "test-admin"
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_create_app_and_enqueue_aab(client: TestClient) -> None:
    created = client.post(
        "/api/apps",
        json={"name": "Demo", "package_id": "com.example.demo"},
    )
    assert created.status_code == 201
    app_id = created.json()["id"]

    queued = client.post(f"/api/apps/{app_id}/jobs", json={"build_type": "aab"})
    assert queued.status_code == 202
    assert queued.json()["status"] == "queued"
    assert queued.json()["requested_task"] == "bundleRelease"
    not_ready = client.get(f"/api/jobs/{queued.json()['id']}/artifact")
    assert not_ready.status_code == 409

    jobs = client.get(f"/api/apps/{app_id}/jobs")
    assert jobs.status_code == 200
    assert len(jobs.json()) == 1


def test_reject_invalid_package_id(client: TestClient) -> None:
    response = client.post(
        "/api/apps",
        json={"name": "Bad App", "package_id": "not-a-package"},
    )
    assert response.status_code == 422


def test_duplicate_package_id_returns_conflict(client: TestClient) -> None:
    payload = {"name": "Demo", "package_id": "com.example.demo"}
    assert client.post("/api/apps", json=payload).status_code == 201
    assert client.post("/api/apps", json=payload).status_code == 409
