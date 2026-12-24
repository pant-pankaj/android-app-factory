import base64
import io
import json
import zipfile
from collections.abc import Generator
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.routers.apps as apps_router
import app.routers.jobs as jobs_router
import app.routers.publishing as publishing_router
from app.database import Base, get_db
from app.main import app
from app.schemas import ProductBrief
from app.security import Principal, current_principal, require_api_token
from app.specs import spec_files
from app.starters import flutter

CERTIFICATE_FIELDS = {
    "certificate_common_name": "Factory QA",
    "certificate_organization": "QA Company",
    "certificate_organizational_unit": "Development",
    "certificate_city": "New York",
    "certificate_state": "New York",
    "certificate_country": "US",
}


def brief(subject: str, **extra) -> dict:
    """A complete product brief whose answers are all about `subject`."""
    return {
        "purpose": f"{subject} lets regular customers order ahead and skip the queue.",
        "audience": f"People who already visit {subject} at least once a week.",
        "features": [f"Browse the {subject} menu", "Pay on collection"],
        "screens": [f"{subject} home", "Basket"],
        "design": f"Warm and handwritten, matching the {subject} shop front.",
        "architecture": f"{subject} uses one module with a repository in front of the menu cache.",
        "technology_reason": f"The {subject} team maintains it and already knows this stack.",
        "data_and_api": f"The {subject} menu is bundled; orders stay on the phone.",
        "privacy": f"{subject} collects no personal data and has no accounts.",
        "acceptance": [f"A {subject} order can be placed offline"],
        "release": f"{subject} staff test it for a week before the public release.",
        **extra,
    }


def app_payload(name: str, package_id: str, **extra) -> dict:
    if "source_repository" not in extra:
        extra.setdefault("brief", brief(name))
    return {"name": name, "package_id": package_id, **CERTIFICATE_FIELDS, **extra}


def ready_repository(package_id: str, subject: str = "Kite Diary") -> dict[str, str]:
    """A Flutter repository that meets the registration requirements."""
    files = spec_files(subject, package_id, "Flutter", ProductBrief(**brief(subject)))
    return files | flutter.files(package_id, subject)


def github_zip(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, content in files.items():
            archive.writestr(f"owner-repo-abc123/{path}", content)
    return buffer.getvalue()


class FakeVault:
    def __init__(self, *args, **kwargs):
        pass

    def retrieve(self, app_id: str) -> bytes:
        return json.dumps({
            "keystore_b64": "dGVzdA==",
            "store_password": "store-pass",
            "key_password": "key-pass",
            "key_alias": "app-upload-test123",
            "store_type": "JKS",
            "certificate_metadata": {
                "subject": {"common_name": "Factory QA", "organization": "QA Company"},
                "certificate_fingerprint_sha256": "a" * 64,
                "certificate_serial_number": "123456",
                "certificate_validity_days": 10000,
            },
        }).encode()


class FakeGitHub:
    def __init__(self, *args, **kwargs):
        pass

    created: ClassVar[list[dict]] = []
    source: ClassVar[dict[str, str]] = {}

    def generate_android_repository(self, name, description, files):
        FakeGitHub.created.append({"description": description, "files": files})
        return f"pant-pankaj/{name}", "main"

    def download_source_archive(self, full_name, branch):
        return github_zip(self.source)

    def provision_app_variables(self, *args, **kwargs):
        return None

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
    app.dependency_overrides[current_principal] = lambda: Principal(username="test-admin", role="admin")
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_create_app_and_enqueue_aab(client: TestClient) -> None:
    created = client.post(
        "/api/apps",
        json=app_payload("Demo", "com.example.demo"),
    )
    assert created.status_code == 201
    assert created.json()["source_repository"].startswith("https://github.com/pant-pankaj/")
    assert created.json()["certificate_common_name"] == "Factory QA"
    assert created.json()["certificate_fingerprint_sha256"] == "a" * 64
    assert created.json()["signing_key_alias"] == "app-upload-test123"
    assert created.json()["certificate_validity_days"] == 10000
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
        json=app_payload("Bad App", "not-a-package"),
    )
    assert response.status_code == 422


def test_duplicate_package_id_returns_conflict(client: TestClient) -> None:
    payload = app_payload("Demo", "com.example.demo")
    assert client.post("/api/apps", json=payload).status_code == 201
    assert client.post("/api/apps", json=payload).status_code == 409


def test_existing_public_repository_is_rejected(client: TestClient, monkeypatch) -> None:
    class PublicGitHub(FakeGitHub):
        def get_repository(self, full_name):
            return {"visibility": "public", "default_branch": "main"}

    monkeypatch.setattr(apps_router, "GitHubActions", PublicGitHub)
    response = client.post(
        "/api/apps",
        json=app_payload(
            "Public", "com.example.publicapp",
            source_repository="https://github.com/example/public",
        ),
    )
    assert response.status_code == 502
    assert "must be private" in response.json()["detail"]



def test_store_listing_metadata_and_publishing_assets_are_app_scoped(
    client: TestClient, monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(publishing_router.settings, "data_root", str(tmp_path))
    created = client.post(
        "/api/apps", json=app_payload("Publishing Test", "com.example.publishing")
    )
    assert created.status_code == 201
    app_id = created.json()["id"]

    metadata = {
        "title": "Publishing Test",
        "short_description": "A test listing",
        "full_description": "Testing app-specific Play Store metadata.",
        "category": "Tools",
        "default_language": "en-US",
        "developer_name": "Factory QA",
        "support_email": "qa@example.com",
        "website": "https://example.com",
        "privacy_policy_url": "https://example.com/privacy",
    }
    saved = client.put(f"/api/apps/{app_id}/publishing/metadata", json=metadata)
    assert saved.status_code == 200
    assert saved.json()["metadata"]["title"] == "Publishing Test"

    png = b"\x89PNG\r\n\x1a\n" + b"test-image-data"
    uploaded = client.post(
        f"/api/apps/{app_id}/publishing/assets",
        json={
            "role": "app_icon",
            "filename": "play-icon.png",
            "mime_type": "image/png",
            "content_base64": base64.b64encode(png).decode("ascii"),
        },
    )
    assert uploaded.status_code == 200
    inventory = client.get(f"/api/apps/{app_id}/publishing").json()
    assert inventory["metadata"]["title"] == "Publishing Test"
    assert inventory["assets"][0]["role"] == "app_icon"

    deleted = client.delete(
        f"/api/apps/{app_id}/publishing/assets/{uploaded.json()['asset']['id']}"
    )
    assert deleted.status_code == 200
    assert client.get(f"/api/apps/{app_id}/publishing").json()["assets"] == []


def test_store_listing_enforces_google_play_text_limits() -> None:
    from pydantic import ValidationError

    from app.routers.publishing import ListingMetadata

    with pytest.raises(ValidationError):
        ListingMetadata(title="T" * 31)
    with pytest.raises(ValidationError):
        ListingMetadata(short_description="S" * 81)



def test_certificate_subject_requires_all_fields_and_iso_country_code(client: TestClient) -> None:
    incomplete = client.post("/api/apps", json={"name": "Missing cert", "package_id": "com.example.missing"})
    assert incomplete.status_code == 422

    invalid_country = client.post(
        "/api/apps",
        json=app_payload("Invalid country", "com.example.invalidcountry", certificate_country="USA"),
    )
    assert invalid_country.status_code == 422

    valid = client.post(
        "/api/apps",
        json=app_payload("Country normalization", "com.example.country", certificate_country="in"),
    )
    assert valid.status_code == 201
    assert valid.json()["certificate_country"] == "IN"
