from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_name: str = "Android App Factory"
    api_host: str = "127.0.0.1"
    api_port: int = 8080
    data_root: str = "./data"
    database_url: str = "sqlite:///./factory.db"
    admin_api_token: str = ""
    keystore_master_key_b64: str = ""
    keystore_vault_root: str = "./data/keystores"
    build_worker_enabled: bool = False
    build_allowed_repositories: str = ""
    build_work_root: str = "./data/work"
    artifact_root: str = "./data/artifacts"
    android_sdk_root: str = ""
    git_executable: str = "git"
    keytool_executable: str = "keytool"
    apksigner_executable: str = "apksigner"
    build_poll_seconds: int = 5
    build_timeout_seconds: int = 1800
    build_clone_timeout_seconds: int = 300

    # GitHub API token is required for private repo provisioning and stays on InterServer.
    github_token: str = ""
    github_api_base_url: str = "https://api.github.com"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
