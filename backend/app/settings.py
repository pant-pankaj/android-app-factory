from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_name: str = "Android App Factory"
    api_host: str = "127.0.0.1"
    api_port: int = 8080
    data_root: str = "./data"
    database_url: str = "sqlite:///./factory.db"
    admin_api_token: str = ""
    # Dashboard login sessions (username/password) expire after this many hours.
    session_hours: int = 12
    keystore_master_key_b64: str = ""
    keystore_vault_root: str = "./data/keystores"
    artifact_root: str = "./data/artifacts"
    keytool_executable: str = "keytool"

    # GitHub API token is required for private repo provisioning and stays on InterServer.
    github_token: str = ""
    github_api_base_url: str = "https://api.github.com"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
