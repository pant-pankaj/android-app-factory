import io
import json
import zipfile
from collections.abc import Generator

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from test_api import FakeGitHub, FakeVault, app_payload

import app.routers.apps as apps_router
import app.routers.auth as auth_router
import app.routers.exports as exports_router
import app.routers.jobs as jobs_router
from app.database import Base, get_db
from app.main import app
from app.models import User
from app.passwords import hash_password
from app.separation import scan_source
from app.settings import settings
from app.starters import TECHNOLOGIES, capacitor, flutter, maui, react_native

ADMIN_PASSWORD = "admin password 123"


@pytest.fixture()
def client(monkeypatch) -> Generator[TestClient, None, None]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_db() -> Generator[Session, None, None]:
        db = factory()
        try:
            yield db
        finally:
            db.close()

    with factory() as db:
        db.add(User(username="admin", role="admin", password_hash=hash_password(ADMIN_PASSWORD)))
        db.commit()
    monkeypatch.setattr(settings, "admin_api_token", "")
    monkeypatch.setattr(settings, "keystore_master_key_b64", "dGVzdA==")
    monkeypatch.setattr(apps_router, "KeystoreVault", FakeVault)
    monkeypatch.setattr(apps_router, "ensure_signing_identity", lambda *args, **kwargs: None)
    monkeypatch.setattr(apps_router, "GitHubActions", FakeGitHub)
    monkeypatch.setattr(exports_router, "GitHubActions", FakeGitHub)
    monkeypatch.setattr(jobs_router, "GitHubActions", FakeGitHub)
    auth_router._failures.clear()
    FakeGitHub.created.clear()
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def sign_in(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def make_client(client: TestClient, admin: dict, username: str, display: str) -> str:
    response = client.post(
        "/api/users", headers=admin,
        json={"username": username, "password": "client password 1", "display_name": display},
    )
    assert response.status_code == 201, response.text
    assert response.json()["role"] == "client"
    return response.json()["id"]


def test_clients_only_see_their_own_apps(client: TestClient) -> None:
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    alice_id = make_client(client, admin, "alice", "Alice's Restaurant")
    make_client(client, admin, "bob", "Bob Movies")

    created = client.post("/api/apps", headers=admin, json=app_payload(
        "Restaurant", "com.alice.restaurant", technology="maui", owner_user_id=alice_id))
    assert created.status_code == 201, created.text
    assert created.json()["technology"] == "maui"
    assert created.json()["owner_username"] == "alice"
    assert ".NET MAUI" in FakeGitHub.created[-1]["files"]["TECH_STACK.md"]
    hidden = client.post("/api/apps", headers=admin, json=app_payload("Internal", "com.me.internal"))
    assert hidden.json()["technology"] == "native"

    alice = sign_in(client, "alice", "client password 1")
    bob = sign_in(client, "bob", "client password 1")
    assert [a["name"] for a in client.get("/api/apps", headers=alice).json()] == ["Restaurant"]
    assert client.get("/api/apps", headers=bob).json() == []
    assert client.get(f"/api/apps/{created.json()['id']}", headers=bob).status_code == 404
    assert client.get(f"/api/apps/{hidden.json()['id']}", headers=alice).status_code == 404
    assert client.get(f"/api/apps/{created.json()['id']}/jobs", headers=alice).status_code == 200
    assert client.get(f"/api/apps/{created.json()['id']}/publishing", headers=alice).status_code == 200
    assert len(client.get("/api/apps", headers=admin).json()) == 2


def test_clients_cannot_use_admin_actions(client: TestClient) -> None:
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    alice_id = make_client(client, admin, "alice", "Alice")
    app_id = client.post("/api/apps", headers=admin, json=app_payload(
        "Restaurant", "com.alice.restaurant", owner_user_id=alice_id)).json()["id"]
    alice = sign_in(client, "alice", "client password 1")

    assert client.post("/api/apps", headers=alice, json=app_payload("X", "com.alice.x")).status_code == 403
    assert client.post(f"/api/apps/{app_id}/jobs", headers=alice, json={"build_type": "apk"}).status_code == 403
    assert client.put(f"/api/apps/{app_id}/publishing/metadata", headers=alice, json={}).status_code == 403
    assert client.get("/api/users", headers=alice).status_code == 403
    assert client.get(f"/api/apps/{app_id}/separation-check", headers=alice).status_code == 403
    assert client.get("/api/auth/me", headers=alice).json() == {"username": "alice", "role": "client"}


def test_app_owner_must_be_a_client(client: TestClient) -> None:
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    response = client.post("/api/apps", headers=admin, json=app_payload("X", "com.x.app", owner_user_id="nope"))
    assert response.status_code == 422
    bad = client.post("/api/apps", headers=admin, json=app_payload("X", "com.x.app", technology="cobol"))
    assert bad.status_code == 422


def test_admin_can_reassign_disable_and_reset_clients(client: TestClient) -> None:
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    alice_id = make_client(client, admin, "alice", "Alice")
    app_id = client.post("/api/apps", headers=admin, json=app_payload("Shop", "com.shop.app")).json()["id"]
    assigned = client.put(f"/api/apps/{app_id}/owner", headers=admin, json={"owner_user_id": alice_id})
    assert assigned.json()["owner_username"] == "alice"
    assert client.get(f"/api/users/{alice_id}/apps", headers=admin).json() == {"apps": 1}

    alice = sign_in(client, "alice", "client password 1")
    assert client.patch(f"/api/users/{alice_id}", headers=admin, json={"is_active": False}).status_code == 200
    assert client.get("/api/apps", headers=alice).status_code == 401
    assert client.post("/api/auth/login", json={"username": "alice", "password": "client password 1"}).status_code == 401
    client.patch(f"/api/users/{alice_id}", headers=admin, json={"is_active": True, "password": "a brand new password"})
    sign_in(client, "alice", "a brand new password")
    assert client.post("/api/users", headers=admin, json={
        "username": "ALICE", "password": "client password 1"}).status_code == 409


def test_separation_check_flags_shared_details_between_clients(client: TestClient) -> None:
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    alice_id = make_client(client, admin, "alice", "Alice")
    bob_id = make_client(client, admin, "bob", "Bob")
    first = client.post("/api/apps", headers=admin, json=app_payload(
        "One", "com.studio.one", owner_user_id=alice_id)).json()["id"]
    client.post("/api/apps", headers=admin, json=app_payload("Two", "com.studio.two", owner_user_id=bob_id))
    client.post("/api/apps", headers=admin, json=app_payload("Three", "com.studio.three", owner_user_id=alice_id))

    result = client.get(f"/api/apps/{first}/separation-check", headers=admin).json()
    messages = " ".join(f["message"] for f in result["findings"])
    assert result["ok"] is False
    assert "Two (Bob)" in messages and "com.studio" in messages
    assert "Three" not in messages  # same client: sharing details is fine
    assert any("FACTORY_OWNER_IDENTIFIERS" in note for note in result["notes"])


def test_scan_source_finds_owner_details() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("repo-abc/lib/main.dart", "const support = 'Owner@Example.com';")
        archive.writestr("repo-abc/README.md", "Nothing personal here")
        archive.writestr("repo-abc/.github/workflows/android-build.yml", "owner@example.com")
        archive.writestr("repo-abc/assets/logo.png", b"owner@example.com")
    findings, scanned = scan_source(buffer.getvalue(), ["owner@example.com", "studio.example"])
    assert scanned == 2
    assert len(findings) == 1
    assert "lib/main.dart" in findings[0]["message"]


@pytest.mark.parametrize("technology", sorted(TECHNOLOGIES))
def test_every_technology_keeps_the_factory_workflow_contract(technology: str) -> None:
    module = TECHNOLOGIES[technology]
    files = module.files("com.client.app", "Client App")
    assert files and ".github/workflows/android-build.yml" not in files
    from test_specs import sample_spec
    shaped = module.files("com.client.app", "Client App", spec=sample_spec("smoke", technology))
    assert shaped and ".github/workflows/android-build.yml" not in shaped
    workflow = yaml.safe_load(module.workflow())
    assert workflow[True]["workflow_dispatch"]["inputs"]["build_type"]["options"] == ["aab", "apk"]
    steps = workflow["jobs"]["release"]["steps"]
    names = [step.get("name") for step in steps]
    assert "Build APK" in names and "Build AAB" in names
    upload = next(step for step in steps if step.get("uses") == "actions/upload-artifact@v4")
    assert upload["with"]["name"] == "android-${{ inputs.build_type }}-${{ github.run_number }}"


def test_flutter_and_maui_starters_use_the_app_identity() -> None:
    project = flutter.files("com.bob.movies", "Bob's Movie Night!")
    assert project["pubspec.yaml"].startswith("name: bob_s_movie_night\n")
    assert "class BobSMovieNightRoot" in project["lib/main.dart"]
    assert "Bob's Movie Night!" in project["lib/main.dart"]
    csharp = maui.files("com.alice.restaurant", "2 Spoons & Co")
    csproj = csharp["App2SpoonsCo.csproj"]
    assert "<ApplicationId>com.alice.restaurant</ApplicationId>" in csproj
    assert "<ApplicationTitle>2 Spoons &amp; Co</ApplicationTitle>" in csproj
    assert "namespace App2SpoonsCo;" in csharp["MauiProgram.cs"]


def test_react_native_and_capacitor_starters_use_the_app_identity() -> None:
    expo = react_native.files("com.carol.recipes", "Carol's <Recipes>")
    config = json.loads(expo["app.json"])["expo"]
    assert config["android"]["package"] == "com.carol.recipes"
    assert config["name"] == "Carol's <Recipes>"
    assert json.loads(expo["package.json"])["name"] == "carol-s-recipes"
    assert "android/" in expo[".gitignore"]
    web = capacitor.files("com.dan.gym", "Dan & Sons Gym")
    assert json.loads(web["capacitor.config.json"]) == {"appId": "com.dan.gym", "appName": "Dan & Sons Gym", "webDir": "www"}
    assert "<title>Dan &amp; Sons Gym</title>" in web["www/index.html"]
    assert "android/\n" not in web[".gitignore"]  # a committed android/ folder is kept and built as is


@pytest.mark.parametrize("technology", ["react_native", "capacitor", "flutter"])
def test_generated_android_projects_take_identity_from_repository_variables(technology: str) -> None:
    steps = yaml.safe_load(TECHNOLOGIES[technology].workflow())["jobs"]["release"]["steps"]
    prepare = next(step for step in steps if "Android project" in (step.get("name") or ""))
    assert "AAF_APPLICATION_ID" in prepare["run"]
    assert "if [[ ! -d android ]]" in prepare["run"]


def test_node_based_starters_build_with_jdk_21() -> None:
    from app.starters import java_version

    steps = yaml.safe_load(capacitor.workflow())["jobs"]["release"]["steps"]
    java = next(step for step in steps if step.get("uses") == "actions/setup-java@v4")
    assert java["with"]["java-version"] == "21" == java_version("capacitor")
    assert java_version("react_native") == "21"
    assert java_version("native") == java_version("flutter") == "17"
