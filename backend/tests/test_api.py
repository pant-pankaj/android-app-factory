from collections.abc import Generator
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.security import require_api_token
import app.routers.apps as apps_router
import app.routers.jobs as jobs_router


class FakeVault:
    def __init__(self, *args, **kwargs):
        pass

    def retrieve(self, app_id: str) -> bytes:
        return json.dumps({
            "keystore_b64": "dGVzdA==",
            "store_password": "store-pass",
            "key_password": "key-pass",
            "key_alias": "app-signing",
            "store_type": "JKS",
        }).encode()


class FakeGitHub:
    def __init__(self, *args, **kwargs):
        pass

    def generate_android_repository(self, name, package_id, description):
        return f"pant-pankaj/{name}", "main"

    def get_repository(self, full_name):
        return {"visibility": "private", "default_branch": "main"}

    def install_workflow(self, *args, **kwargs):
        return None

    def provision_secrets(self, *args, **kwargs):
        return None

    def dispatch(self, full_name, branch, build_type):
        return "a" * 40, f"https://github.com/{full_name}/actions"

    def latest_run(self, *args, **kwargs):
        return None

    def close(self):
        return None


@pytest.fixture()
def client(monkeypatch) -> Generator[TestClient, None, None]:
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

    monkeypatch.setattr(apps_router.settings, "keystore_master_key_b64", "dGVzdA==")
    monkeypatch.setattr(apps_router, "KeystoreVault", FakeVault)
    monkeypatch.setattr(apps_router, "ensure_signing_identity", lambda *args, **kwargs: None)
    monkeypatch.setattr(apps_router, "GitHubActions", FakeGitHub)
    monkeypatch.setattr(jobs_router, "GitHubActions", FakeGitHub)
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
    assert created.json()["source_repository"].startswith("https://github.com/pant-pankaj/")
    app_id = created.json()["id"]

    queued = client.post(f"/api/apps/{app_id}/jobs", json={"build_type": "aab"})
    assert queued.status_code == 202
    assert queued.json()["status"] == "queued"
    assert queued.json()["requested_task"] == "bundleRelease"
    assert queued.json()["source_revision"] == "a" * 40
    assert queued.json()["github_run_url"].startswith("https://github.com/")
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


def test_existing_public_repository_is_rejected(client: TestClient, monkeypatch) -> None:
    class PublicGitHub(FakeGitHub):
        def get_repository(self, full_name):
            return {"visibility": "public", "default_branch": "main"}

    monkeypatch.setattr(apps_router, "GitHubActions", PublicGitHub)
    response = client.post(
        "/api/apps",
        json={
            "name": "Public",
            "package_id": "com.example.publicapp",
            "source_repository": "https://github.com/example/public",
        },
    )
    assert response.status_code == 502
    assert "must be private" in response.json()["detail"]
