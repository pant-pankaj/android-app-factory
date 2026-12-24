import httpx
import pytest

from app.github_actions import GitHubActions, GitHubIntegrationError, repository_name
from app.starters import native


def test_repository_name_accepts_canonical_github_url() -> None:
    assert repository_name("https://github.com/example/my-app.git") == "example/my-app"


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/example/app",
        "https://github.com/example/app/tree/main",
        "https://evil.example/example/app",
        "https://github.com/example/app?token=unsafe",
    ],
)
def test_repository_name_rejects_non_repository_urls(url: str) -> None:
    with pytest.raises(GitHubIntegrationError):
        repository_name(url)


def test_starter_project_has_package_and_signing_configuration() -> None:
    project = native.files("com.example.generated")
    assert "app/build.gradle.kts" in project
    assert 'applicationId = "com.example.generated"' in project["app/build.gradle.kts"]
    assert "AAF_SIGNING_STORE_PASSWORD" in project["app/build.gradle.kts"]
    assert "com.example.generated" in project[
        "app/src/main/kotlin/com/example/generated/MainActivity.kt"
    ]
    assert ".github/workflows/android-build.yml" not in project


def test_release_workflow_builds_and_uploads_both_artifact_types() -> None:
    workflow = native.workflow()
    assert "workflow_dispatch:" in workflow
    assert "gradle-version: '9.4.1'" in workflow
    assert ":app:assembleRelease" in workflow
    assert ":app:bundleRelease" in workflow
    assert "actions/upload-artifact@v4" in workflow
    assert "test \"$EXPECTED\" = \"$ACTUAL\"" in workflow



def test_latest_run_matches_requested_build_type() -> None:
    client = GitHubActions.__new__(GitHubActions)
    calls = []

    def fake_request(method: str, path: str, **kwargs):
        calls.append(path)
        if path.endswith("/runs"):
            return {"workflow_runs": [
                {"id": 200, "head_sha": "same-sha"},
                {"id": 100, "head_sha": "same-sha"},
            ]}
        if path.endswith("/200/jobs"):
            return {"jobs": [{"steps": [
                {"name": "Build APK", "conclusion": "success"},
                {"name": "Build AAB", "conclusion": "skipped"},
            ]}]}
        if path.endswith("/100/jobs"):
            return {"jobs": [{"steps": [
                {"name": "Build APK", "conclusion": "skipped"},
                {"name": "Build AAB", "conclusion": "success"},
            ]}]}
        raise AssertionError(path)

    client._request = fake_request
    selected = client.latest_run("owner/repo", "main", "same-sha", "aab")
    assert selected == {"id": 100, "head_sha": "same-sha"}
    assert calls == [
        "/repos/owner/repo/actions/workflows/android-build.yml/runs",
        "/repos/owner/repo/actions/runs/200/jobs",
        "/repos/owner/repo/actions/runs/100/jobs",
    ]


def test_latest_run_does_not_guess_when_matching_build_step_is_missing() -> None:
    client = GitHubActions.__new__(GitHubActions)

    def fake_request(method: str, path: str, **kwargs):
        if path.endswith("/runs"):
            return {"workflow_runs": [{"id": 200, "head_sha": "same-sha"}]}
        return {"jobs": [{"steps": [
            {"name": "Build APK", "conclusion": "success"},
            {"name": "Build AAB", "conclusion": "skipped"},
        ]}]}

    client._request = fake_request
    assert client.latest_run("owner/repo", "main", "same-sha", "aab") is None


@pytest.mark.parametrize(("status", "writes"), [(200, 0), (404, 1)])
def test_a_repository_keeps_its_own_release_workflow(status: int, writes: int) -> None:
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request.method)
        return httpx.Response(status if request.method == "GET" else 201, json={"content": ""})

    github = GitHubActions(token="test")
    github.client = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(respond))
    github.install_workflow("owner/repo", "main", "flutter")
    assert requests.count("PUT") == writes
