from app.settings import Settings


def test_worker_is_disabled_by_default() -> None:
    config = Settings(_env_file=None)
    assert config.build_worker_enabled is False
    assert config.build_allowed_repositories == ""


def test_worker_configuration_has_safe_defaults() -> None:
    config = Settings(_env_file=None)
    assert config.build_poll_seconds > 0
    assert config.build_timeout_seconds > 0
    assert config.build_clone_timeout_seconds > 0
    assert config.git_executable == "git"
    assert config.keytool_executable == "keytool"
    assert config.apksigner_executable == "apksigner"


def test_github_integration_is_unconfigured_by_default() -> None:
    config = Settings(_env_file=None)
    assert config.github_token == ""
    assert config.github_api_base_url == "https://api.github.com"
