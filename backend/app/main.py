from contextlib import asynccontextmanager
from pathlib import Path

from sqlalchemy import inspect, text

from fastapi import FastAPI

from app.database import Base, engine
from app import models  # noqa: F401 - registers ORM tables with Base
from app.routers import apps, exports, job_detail, jobs, publishing
from app.settings import settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    Path(settings.data_root).mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    # Lightweight forward-only migration for installations created before GitHub run metadata.
    additions = {
        "app_projects": {"github_default_branch": "VARCHAR(255)"},
        "build_jobs": {
            "source_revision": "VARCHAR(64)",
            "github_run_id": "INTEGER",
            "github_run_url": "VARCHAR(1000)",
            "github_artifact_id": "INTEGER",
        },
    }
    with engine.begin() as connection:
        inspector = inspect(connection)
        for table, columns in additions.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)
app.include_router(apps.router)
app.include_router(exports.router)
app.include_router(publishing.router)
app.include_router(jobs.router)
app.include_router(job_detail.router)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    """Liveness endpoint; does not disclose filesystem paths or secret configuration."""
    return {"status": "ok", "service": "android-app-factory-api"}
