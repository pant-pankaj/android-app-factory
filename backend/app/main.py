from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app.database import Base, engine
from app import models  # noqa: F401 - registers ORM tables with Base
from app.routers import apps, job_detail, jobs
from app.settings import settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    Path(settings.data_root).mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)
app.include_router(apps.router)
app.include_router(jobs.router)
app.include_router(job_detail.router)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    """Liveness endpoint; does not disclose filesystem paths or secret configuration."""
    return {"status": "ok", "service": "android-app-factory-api"}
