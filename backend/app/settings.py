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

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
