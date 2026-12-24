import pytest
from test_api import FakeGitHub, app_payload, brief, ready_repository
from test_clients import ADMIN_PASSWORD, client, sign_in  # noqa: F401 - fixture

from app import starters
from app.distinctness import build_profile, compare_profiles
from app.repo_check import WORKFLOW_PATH, check_repository, workflow_problems
from app.repo_files import RepoFiles
from app.specs import SPEC_FILES
from app.starters.common import Look

REPOSITORY = "https://github.com/owner/kite-diary"


def check(files: dict[str, str], technology: str = "flutter", package_id: str = "com.kite.diary") -> list[str]:
    return check_repository(RepoFiles.from_mapping(files), technology, package_id)["problems"]


def test_new_app_gets_its_own_specs_and_no_starter_code(client) -> None:  # noqa: F811
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    created = client.post("/api/apps", headers=admin, json=app_payload("Bakery", "com.anna.bakery"))
    assert created.status_code == 201, created.text
    assert created.json()["has_specs"] is True
    files = FakeGitHub.created[-1]["files"]
    assert set(files) == set(SPEC_FILES)
    assert "Browse the Bakery menu" in files["APP_SPEC.md"]
    assert "com.anna.bakery" in files["RELEASE.md"]


def test_scaffold_is_opt_in_and_uses_the_brand_colours(client) -> None:  # noqa: F811
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    payload = app_payload(
        "Bakery", "com.anna.bakery", include_scaffold=True, technology="react_native",
        brief=brief("Bakery", primary_color="#AA3300", background_color="#FFF4E0"),
    )
    assert client.post("/api/apps", headers=admin, json=payload).status_code == 201
    files = FakeGitHub.created[-1]["files"]
    assert set(SPEC_FILES) < set(files)
    assert "#AA3300" in files["App.js"] and "#FFF4E0" in files["App.js"]


def test_new_repository_needs_a_brief(client) -> None:  # noqa: F811
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    payload = app_payload("Bakery", "com.anna.bakery")
    del payload["brief"]
    assert client.post("/api/apps", headers=admin, json=payload).status_code == 422
    assert not FakeGitHub.created


def test_existing_repository_is_registered_only_when_ready(client, monkeypatch) -> None:  # noqa: F811
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    payload = app_payload("Kite Diary", "com.kite.diary", technology="flutter", source_repository=REPOSITORY)
    question = {"source_repository": REPOSITORY, "technology": "flutter", "package_id": "com.kite.diary"}
    files = ready_repository("com.kite.diary")

    monkeypatch.setattr(FakeGitHub, "source", {k: v for k, v in files.items() if k != "TEST_PLAN.md"})
    refused = client.post("/api/apps", headers=admin, json=payload)
    assert refused.status_code == 422
    assert "TEST_PLAN.md is missing" in refused.json()["detail"]
    assert client.get("/api/apps", headers=admin).json() == []
    assert client.post("/api/apps/check-repository", headers=admin, json=question).json()["problems"]

    monkeypatch.setattr(FakeGitHub, "source", files)
    assert client.post("/api/apps/check-repository", headers=admin, json=question).json()["problems"] == []
    accepted = client.post("/api/apps", headers=admin, json=payload)
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["source_repository"] == REPOSITORY
    assert not FakeGitHub.created


def test_separation_check_reports_copied_specs(client, monkeypatch) -> None:  # noqa: F811
    admin = sign_in(client, "admin", ADMIN_PASSWORD)
    monkeypatch.setattr(FakeGitHub, "source", ready_repository("com.kite.diary"))
    first = client.post("/api/apps", headers=admin, json=app_payload(
        "Kite Diary", "com.kite.diary", technology="flutter", source_repository=REPOSITORY)).json()
    client.post("/api/apps", headers=admin, json=app_payload(
        "Kite Copy", "org.other.copy", brief=brief("Kite Diary")))
    client.post("/api/apps", headers=admin, json=app_payload("Bakery", "com.anna.bakery"))

    result = client.get(f"/api/apps/{first['id']}/separation-check", headers=admin).json()
    copied = [item["message"] for item in result["findings"] if "most of its text" in item["message"]]
    assert len(copied) == 1 and "Kite Copy" in copied[0]


@pytest.mark.parametrize("technology", sorted(starters.TECHNOLOGIES))
def test_standard_workflows_and_scaffolds_pass_the_repository_check(technology: str) -> None:
    module = starters.get(technology)
    specs = {name: ready_repository("com.kite.diary")[name] for name in SPEC_FILES}
    files = specs | module.files("com.kite.diary", "Kite Diary", Look()) | {WORKFLOW_PATH: module.workflow()}
    assert check_repository(RepoFiles.from_mapping(files), technology, "com.kite.diary") == {
        "problems": [], "warnings": []}


@pytest.mark.parametrize(("change", "expected"), [
    ({"DESIGN_SYSTEM.md": "# Design\n\n## Colours\n"}, "almost no content"),
    ({"DESIGN_SYSTEM.md": "# Design\n\nThe palette and typography are TBD until the client replies."}, "placeholder"),
    ({"android/app/upload.jks": ""}, "signing keys"),
    ({"android/app/build.gradle.kts": 'applicationId = "com.other.app"'}, "com.other.app"),
])
def test_repository_check_explains_what_is_wrong(change: dict[str, str], expected: str) -> None:
    problems = check(ready_repository("com.kite.diary") | change)
    assert len(problems) == 1 and expected in problems[0]


def test_repository_check_allows_debug_key_and_rejects_wrong_technology() -> None:
    files = ready_repository("com.kite.diary") | {"android/app/debug.keystore": ""}
    assert check(files) == []
    assert "does not look like a maui project" in check(files, technology="maui")[0]


@pytest.mark.parametrize(("old", "new", "expected"), [
    ("  workflow_dispatch:", "  push:\n  workflow_dispatch:", "workflow_dispatch only"),
    ("- name: Build AAB", "- name: Bundle", "'Build APK' and 'Build AAB'"),
    ("if: inputs.build_type == 'apk'", "if: always()", "'Build APK' step needs"),
    ("name: android-${{ inputs.build_type }}-", "name: release-", "upload an artifact named"),
    ("secrets.AAF_SIGNING_KEY_ALIAS", "secrets.MY_ALIAS", "AAF_SIGNING_KEY_ALIAS"),
])
def test_own_workflow_must_keep_the_contract(old: str, new: str, expected: str) -> None:
    source = starters.flutter.workflow()
    assert old in source
    problems = workflow_problems(source.replace(old, new))
    assert len(problems) == 1 and expected in problems[0]


def test_profiles_flag_shared_code_and_identical_dependencies() -> None:
    def profile(name: str, code: str, packages: list[str]) -> dict:
        manifest = '{"dependencies": {' + ", ".join(f'"{item}": "1"' for item in packages) + "}}"
        return build_profile(RepoFiles.from_mapping({
            **ready_repository("com.x.y", name), "package.json": manifest, "src/game.js": code * 40}))

    packages = ["react", "react-native", "expo", "zustand"]
    kite = profile("Kite Diary", "const a = 1; ", packages)
    copy = compare_profiles(kite, profile("Bakery", "const a = 1; ", packages), "Bakery")
    assert [item["level"] for item in copy] == ["warning", "warning"]
    assert compare_profiles(kite, profile("Bakery", "let b = 2; ", [*packages, "luxon"]), "Bakery") == []
