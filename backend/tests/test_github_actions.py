import pytest

from app.github_actions import GitHubIntegrationError, _starter_project, _workflow_source, repository_name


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
    project = _starter_project("com.example.generated")
    assert "app/build.gradle.kts" in project
    assert 'applicationId = "com.example.generated"' in project["app/build.gradle.kts"]
    assert "AAF_SIGNING_STORE_PASSWORD" in project["app/build.gradle.kts"]
    assert "com.example.generated" in project[
        "app/src/main/java/com/example/generated/MainActivity.java"
    ]
    assert ".github/workflows/android-build.yml" not in project


def test_release_workflow_builds_and_uploads_both_artifact_types() -> None:
    workflow = _workflow_source()
    assert "workflow_dispatch:" in workflow
    assert "gradle-version: '8.9'" in workflow
    assert ":app:assembleRelease" in workflow
    assert ":app:bundleRelease" in workflow
    assert "actions/upload-artifact@v4" in workflow
    assert "test \"$EXPECTED\" = \"$ACTUAL\"" in workflow
