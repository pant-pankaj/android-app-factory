from app.settings import Settings


def test_signing_tool_defaults() -> None:
    config = Settings(_env_file=None)
    assert config.keytool_executable == "keytool"


def test_legacy_worker_variables_are_ignored(monkeypatch) -> None:
    monkeypatch.setenv("BUILD_WORKER_ENABLED", "true")
    monkeypatch.setenv("BUILD_WORK_ROOT", "D:/old/work")
    config = Settings(_env_file=None)
    assert not hasattr(config, "build_worker_enabled")


def test_github_integration_is_unconfigured_by_default() -> None:
    config = Settings(_env_file=None)
    assert config.github_token == ""
    assert config.github_api_base_url == "https://api.github.com"
