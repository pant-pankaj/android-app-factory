from fastapi import FastAPI

from app.settings import settings

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    """Liveness endpoint; does not disclose filesystem paths or secret configuration."""
    return {"status": "ok", "service": "android-app-factory-api"}
