"""Specification-first generation: each app gets its own eight linked spec files and a
project built from them, and close matches with earlier apps need a stated reason."""

import copy
import io
import json
import re
import zipfile
from pathlib import Path

import pytest
import yaml
from test_api import FakeGitHub, app_payload, client, github_zip  # noqa: F401 - client is a fixture

from app import starters
from app.specs import consistency, difference
from app.specs.brief import ClientBrief
from app.specs.decide import SpecError, build_spec
from app.specs.render import FILENAMES, render_documents

SAMPLES = Path(__file__).resolve().parent.parent / "app" / "specs" / "samples"


def sample_brief(name: str) -> dict:
    return json.loads((SAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def sample_spec(name: str, technology: str | None = None) -> dict:
    brief = ClientBrief.model_validate(sample_brief(name))
    return build_spec(brief, technology, "Testing this technology on purpose" if technology else None)


def packages(spec: dict) -> set[str]:
    return {p["name"] for d in spec["dependencies"] if d["status"] == "auto" for p in d["packages"]}


# ------------------------------------------------------------------ two contrasting clients

def test_two_contrasting_clients_get_genuinely_different_apps() -> None:
    mandi, sukoon = sample_spec("mandi_ledger"), sample_spec("sukoon_physio")
    assert mandi["technology"]["choice"] == "native"        # low-end phones, offline, Java team
    assert sukoon["technology"]["choice"] == "react_native"  # React team, iOS planned
    assert mandi["architecture"]["navigation"]["pattern"] == "home_list"
    assert sukoon["architecture"]["navigation"]["pattern"] == "bottom_tabs"
    assert mandi["architecture"]["data_strategy"]["name"] == "local_only"
    assert sukoon["architecture"]["data_strategy"]["name"] == "network_first_cache"
    assert not packages(mandi) & packages(sukoon)
    assert {p["name"] for p in mandi["permissions"]} == set()  # no network, no device features needing one
    assert {p["name"] for p in sukoon["permissions"]} == {"android.permission.INTERNET", "android.permission.POST_NOTIFICATIONS"}
    assert mandi["design"]["typography"] != sukoon["design"]["typography"]
    assert mandi["design"]["shape"] != sukoon["design"]["shape"]
    assert mandi["design"]["touch_target"] == 56 and sukoon["design"]["touch_target"] == 48
    assert difference.findings(sukoon, [{"id": "x", "app_name": "Mandi Khata", "client": "Sharma", "spec": mandi}]) == []


@pytest.mark.parametrize("name", ["mandi_ledger", "sukoon_physio", "smoke"])
@pytest.mark.parametrize("technology", sorted(starters.TECHNOLOGIES))
def test_every_spec_on_every_technology_is_consistent(name: str, technology: str) -> None:
    spec = sample_spec(name, technology)
    docs = render_documents(spec, {"package_id": "com.example.app"})
    assert consistency.report(spec, docs) == {"ok": True, "problems": []}
    files = starters.get(technology).files("com.example.app", spec["app"]["name"], spec=spec)
    assert consistency.check_project(spec, files) == []
    text = "\n".join(files.values())
    assert "ready to customize" not in text  # no fixed Factory placeholder screen
    assert spec["design"]["color"].get("light", spec["design"]["color"].get("dark"))["primary"].lstrip("#").upper() in text.upper()
    for screen in spec["screens"]:
        assert screen["title"] in text or screen["title"].replace("&", "&amp;") in text


# ------------------------------------------------------------------ the eight files relate to each other

def test_eight_files_link_to_each_other_and_every_link_resolves() -> None:
    spec = sample_spec("sukoon_physio")
    docs = render_documents(spec)
    assert set(FILENAMES) | {"spec.json"} == set(docs)
    for name in FILENAMES:
        for other in FILENAMES:
            if other != name:
                assert f"]({other}" in docs[name], f"{name} must link to {other}"
    # every feature is traced from product spec to stack, privacy and tests
    tech = docs["TECH_STACK.md"]
    for f in spec["features"]:
        assert f'id="{f["id"].lower()}"' in docs["APP_SPEC.md"]
        assert f"[{f['id']}](APP_SPEC.md#{f['id'].lower()})" in docs["TEST_PLAN.md"]
    notifications = next(d for d in spec["dependencies"] if d["need"] == "local_notifications")
    assert f"[{notifications['id']}](TECH_STACK.md#{notifications['id'].lower()})" in docs["SECURITY_PRIVACY.md"]
    assert "[F-04](APP_SPEC.md#f-04)" in tech  # reminders feature explains the notifications package


def test_consistency_catches_files_that_disagree() -> None:
    spec = sample_spec("mandi_ledger")
    broken = copy.deepcopy(spec)
    broken["tests"] = [t for t in broken["tests"] if "F-02" not in t["covers"]]
    assert any("F-02" in p and "no test" in p for p in consistency.check_spec(broken))

    broken = copy.deepcopy(spec)
    broken["permissions"].append({"id": "P-09", "name": "android.permission.CAMERA", "runtime": True,
                                  "features": [], "dependencies": [], "rationale": "x"})
    problems = consistency.check_spec(broken)
    assert any("P-09" in p and "not tied to a feature" in p for p in problems)

    docs = render_documents(spec)
    docs["TEST_PLAN.md"] = docs["TEST_PLAN.md"].replace('<a id="t-01"></a>', "")
    assert any("T-01" in p and "no target" in p for p in consistency.check_documents(spec, docs))

    docs = render_documents(spec)
    docs["RELEASE.md"] = docs["RELEASE.md"].replace("(SECURITY_PRIVACY.md)", "(elsewhere)")
    assert any("RELEASE.md does not link to SECURITY_PRIVACY.md" in p for p in consistency.check_documents(spec, docs))

    files = starters.native.files("com.example.app", "Mandi Khata", spec=spec)
    files["app/src/main/AndroidManifest.xml"] += '<uses-permission android:name="android.permission.INTERNET" />'
    assert consistency.check_project(spec, files) == [
        "Project declares android.permission.INTERNET, which is not in the permission register"]


# ------------------------------------------------------------------ nothing forced by default

def test_a_simple_brief_gets_no_libraries_and_no_permissions() -> None:
    brief = ClientBrief.model_validate({
        "client_name": "Corner Bakery", "app_name": "Bake Timer",
        "purpose": "Time each batch of bread with a list of named timers.",
        "problem": "Bakers use kitchen timers that cannot be labelled.",
        "audience": "Two bakers in one kitchen.",
        "features": [{"name": "Batch timers", "description": "Start, pause and name timers for each batch."}],
        "brand": {"primary_color": "#7A3E1D", "personality": "playful"},
        "team_skills": ["kotlin_java"],
    })
    spec = build_spec(brief)
    assert spec["technology"]["choice"] == "native"
    assert packages(spec) == set()
    assert spec["permissions"] == []
    files = starters.native.files("com.cornerbakery.timer", "Bake Timer", spec=spec)
    assert "implementation(" not in files["app/build.gradle.kts"]
    assert "uses-permission" not in files["app/src/main/AndroidManifest.xml"]
    flutter = starters.flutter.files("com.cornerbakery.timer", "Bake Timer", spec=build_spec(brief, "flutter", "Comparing the Flutter output"))
    assert re.search(r"dependencies:\n  flutter:\n    sdk: flutter\n\n", flutter["pubspec.yaml"])
    assert json.loads(flutter[".factory/android.json"])["permissions"] == []


def test_no_analytics_ads_or_tracking_unless_the_brief_asks() -> None:
    spec = sample_spec("sukoon_physio")
    assert {"analytics", "crash_reporting"}.isdisjoint({d["need"] for d in spec["dependencies"]})
    assert "No analytics" in spec["architecture"]["decisions"][5]["decision"]
    brief = sample_brief("sukoon_physio") | {"analytics": "privacy_friendly"}
    spec = build_spec(ClientBrief.model_validate(brief))
    analytics = next(d for d in spec["dependencies"] if d["need"] == "analytics")
    assert analytics["status"] == "manual" and analytics["packages"] == []


def test_choosing_the_technology_yourself_needs_a_reason() -> None:
    brief = ClientBrief.model_validate(sample_brief("mandi_ledger"))
    with pytest.raises(SpecError):
        build_spec(brief, "flutter", "because")
    spec = build_spec(brief, "flutter", "Client wants to try Flutter for a later iOS version")
    assert spec["technology"]["choice"] == "flutter" and spec["technology"]["recommended"] == "native"
    assert "Client wants to try Flutter" in render_documents(spec)["TECH_STACK.md"]


def test_brief_rejects_references_to_unknown_things() -> None:
    brief = sample_brief("mandi_ledger")
    brief["features"][0]["entities"] = ["Invoice"]
    with pytest.raises(ValueError, match="Invoice"):
        ClientBrief.model_validate(brief)


@pytest.mark.parametrize("technology", ["flutter", "react_native", "capacitor"])
def test_workflows_apply_the_spec_settings_to_generated_android_folders(technology: str) -> None:
    steps = yaml.safe_load(starters.get(technology).workflow())["jobs"]["release"]["steps"]
    prepare = next(step for step in steps if "Android project" in (step.get("name") or ""))
    assert ".factory/android.json" in prepare["run"]
    assert "AAF_MANIFEST=" in prepare["run"]


# ------------------------------------------------------------------ API flow

def draft(client, name: str = "sukoon_physio", **extra):  # noqa: F811
    response = client.post("/api/specs", json={"brief": sample_brief(name), **extra})
    assert response.status_code == 201, response.text
    return response.json()


def spec_app(name: str, package_id: str, spec_id: str, **extra) -> dict:
    payload = app_payload(name, package_id, spec_id=spec_id, **extra)
    payload.pop("brief", None)
    return payload


def test_spec_flow_from_brief_to_generated_repository(client) -> None:  # noqa: F811
    FakeGitHub.created.clear()
    spec = draft(client)
    assert spec["status"] == "draft" and spec["technology"] == "react_native"
    assert spec["consistency"]["ok"] is True
    assert set(spec["documents"]) == set(FILENAMES) | {"spec.json"}

    payload = spec_app("Sukoon Care", "in.sukoon.care", spec["id"])
    assert client.post("/api/apps", json=payload).status_code == 422  # not approved yet

    approved = client.post(f"/api/specs/{spec['id']}/approve", json={}).json()
    assert approved["status"] == "approved" and approved["approved_by"] == "test-admin"
    assert "approved" in approved["documents"]["APP_SPEC.md"].split("\n")[2]

    assert client.post("/api/apps", json={**payload, "name": "Something Else"}).status_code == 422
    created = client.post("/api/apps", json=payload)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["technology"] == "react_native" and body["spec_id"] == spec["id"] and body["has_specs"] is True
    files = FakeGitHub.created[-1]["files"]
    for name in FILENAMES:  # the eight files at the repository root, where the repository check expects them
        assert name in files
    assert "`in.sukoon.care`" in files["RELEASE.md"]
    assert {".factory/spec.json", "src/theme.js", ".factory/android.json", "App.js"} <= set(files)
    assert client.get(f"/api/specs/{spec['id']}").json()["status"] == "used"
    again = client.post("/api/apps", json={**payload, "package_id": "in.sukoon.care2"})
    assert again.status_code == 409  # each app needs its own specification


def test_generated_repository_passes_the_factorys_own_repository_check(client) -> None:  # noqa: F811
    from app.repo_check import check_repository
    from app.repo_files import RepoFiles

    for name, package in (("mandi_ledger", "in.sharma.mandikhata"), ("sukoon_physio", "in.sukoon.care")):
        spec = draft(client, name)
        client.post(f"/api/specs/{spec['id']}/approve", json={})
        brief_name = sample_brief(name)["app_name"]
        assert client.post("/api/apps", json=spec_app(brief_name, package, spec["id"])).status_code == 201
        files = FakeGitHub.created[-1]["files"]
        result = check_repository(RepoFiles.from_mapping(files), spec["technology"], package)
        assert result["problems"] == [], result


def test_two_generated_apps_pass_the_copy_check(client) -> None:  # noqa: F811
    from app.distinctness import build_profile, compare_profiles
    from app.repo_files import RepoFiles

    profiles = []
    for name, package in (("mandi_ledger", "in.sharma.mandikhata"), ("sukoon_physio", "in.sukoon.care")):
        spec = draft(client, name)
        client.post(f"/api/specs/{spec['id']}/approve", json={})
        client.post("/api/apps", json=spec_app(sample_brief(name)["app_name"], package, spec["id"]))
        profiles.append(build_profile(RepoFiles.from_mapping(FakeGitHub.created[-1]["files"])))
    assert compare_profiles(profiles[0], profiles[1], "other") == []


def test_specification_only_repository_when_the_project_is_switched_off(client) -> None:  # noqa: F811
    spec = draft(client, "mandi_ledger")
    client.post(f"/api/specs/{spec['id']}/approve", json={})
    created = client.post("/api/apps", json=spec_app("Mandi Khata", "in.sharma.mk", spec["id"], include_scaffold=False))
    assert created.status_code == 201, created.text
    files = FakeGitHub.created[-1]["files"]
    assert set(files) == set(FILENAMES) | {".factory/spec.json"}


def test_spec_cannot_be_combined_with_a_brief_or_an_existing_repository(client) -> None:  # noqa: F811
    spec = draft(client, "mandi_ledger")
    client.post(f"/api/specs/{spec['id']}/approve", json={})
    both = app_payload("Mandi Khata", "in.sharma.mk2", spec_id=spec["id"])  # carries a hand-written brief too
    assert client.post("/api/apps", json=both).status_code == 422
    existing = spec_app("Mandi Khata", "in.sharma.mk3", spec["id"], source_repository="https://github.com/o/r")
    assert client.post("/api/apps", json=existing).status_code == 422


def test_hand_written_brief_still_works(client) -> None:  # noqa: F811
    created = client.post("/api/apps", json=app_payload("Corner Cafe", "com.cornercafe.app"))
    assert created.status_code == 201, created.text
    assert created.json()["technology"] == "native" and created.json()["spec_id"] is None


def test_hand_written_scaffold_text_stays_readable(client) -> None:  # noqa: F811
    from test_api import brief

    from app.specs.tokens import contrast

    payload = app_payload("Sunny", "com.sunny.app", technology="flutter", include_scaffold=True,
                          brief=brief("Sunny", primary_color="#F7C948", background_color="#FFFFFF"))
    assert client.post("/api/apps", json=payload).status_code == 201
    main = FakeGitHub.created[-1]["files"]["lib/main.dart"]
    text = re.search(r"TextStyle\(fontSize: 20, color: Color\(0xFF([0-9A-F]{6})\)", main).group(1)
    assert contrast("#" + text, "#FFFFFF") >= 4.5


def test_close_match_with_another_clients_app_needs_a_reason(client) -> None:  # noqa: F811
    first = draft(client)
    client.post(f"/api/specs/{first['id']}/approve", json={})
    copycat = sample_brief("sukoon_physio") | {"client_name": "Another Clinic", "app_name": "Sukoon Care+"}
    second = client.post("/api/specs", json={"brief": copycat}).json()
    assert len(second["difference"]) == 1
    finding = second["difference"][0]
    assert finding["id"] == first["id"] and not finding["same_client"]
    assert any("dependency set" in s for s in finding["shared"])
    assert any("same look" in s for s in finding["shared"])

    refused = client.post(f"/api/specs/{second['id']}/approve", json={})
    assert refused.status_code == 422
    assert refused.json()["detail"]["findings"][0]["id"] == first["id"]
    ok = client.post(f"/api/specs/{second['id']}/approve",
                     json={"acknowledgements": {first["id"]: "Same franchise brand guidelines, signed off by both owners"}})
    assert ok.status_code == 200
    assert ok.json()["acknowledgements"][first["id"]]["reason"].startswith("Same franchise")

    different = draft(client, "mandi_ledger")
    assert different["difference"] == []


def test_draft_can_be_revised_until_approved(client) -> None:  # noqa: F811
    spec = draft(client, "mandi_ledger")
    brief = sample_brief("mandi_ledger")
    brief["brand"]["personality"] = "friendly"
    revised = client.put(f"/api/specs/{spec['id']}", json={"brief": brief}).json()
    assert revised["summary"]["personality"] == "friendly"
    assert client.put(f"/api/specs/{spec['id']}", json={"brief": brief, "technology_override": "flutter"}).status_code == 422
    client.post(f"/api/specs/{spec['id']}/approve", json={})
    assert client.put(f"/api/specs/{spec['id']}", json={"brief": brief}).status_code == 409


def test_spec_download_and_samples(client) -> None:  # noqa: F811
    samples = client.get("/api/specs/samples").json()
    assert {s["key"] for s in samples} == {"mandi_ledger", "sukoon_physio"}
    spec = draft(client)
    archive = zipfile.ZipFile(io.BytesIO(client.get(f"/api/specs/{spec['id']}/download").content))
    assert sorted(archive.namelist()) == sorted(f"spec/{n}" for n in [*FILENAMES, "spec.json"])


def test_handover_export_carries_the_specification(client) -> None:  # noqa: F811
    from app.database import get_db
    from app.main import app as fastapi_app
    from app.models import AppProject
    from app.routers.exports import _handover_document, _spec_handover

    spec = draft(client, "mandi_ledger")
    client.post(f"/api/specs/{spec['id']}/approve", json={})
    created = client.post("/api/apps", json=spec_app("Mandi Khata", "in.sharma.mandikhata", spec["id"])).json()
    db = next(fastapi_app.dependency_overrides[get_db]())
    project = db.get(AppProject, created["id"])
    section, docs = _spec_handover(db, project)
    assert set(docs) == set(FILENAMES) | {"spec.json"}
    assert "`in.sharma.mandikhata`" in docs["RELEASE.md"]
    document = _handover_document(project, {"store_type": "JKS", "key_alias": "a"}, None, None, [], section)
    assert "## Specification" in document and "Native Android (Kotlin" in document
