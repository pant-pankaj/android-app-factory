from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import inspect, text

from app import models  # noqa: F401 - registers ORM tables with Base
from app.database import Base, engine
from app.routers import apps, auth, exports, job_detail, jobs, publishing, specs, users
from app.settings import settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    Path(settings.data_root).mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    additions = {
        "app_projects": {
            "github_default_branch": "VARCHAR(255)",
            "signing_key_alias": "VARCHAR(120)",
            "certificate_common_name": "VARCHAR(128)",
            "certificate_organization": "VARCHAR(128)",
            "certificate_organizational_unit": "VARCHAR(128)",
            "certificate_city": "VARCHAR(128)",
            "certificate_state": "VARCHAR(128)",
            "certificate_country": "VARCHAR(2)",
            "certificate_fingerprint_sha256": "VARCHAR(64)",
            "certificate_serial_number": "VARCHAR(128)",
            "certificate_validity_days": "INTEGER",
            "technology": "VARCHAR(24)",
            "source_profile": "TEXT",
            "owner_user_id": "VARCHAR(36)",
            "spec_id": "VARCHAR(36)",
        },
        "users": {
            "display_name": "VARCHAR(120)",
        },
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
    version="0.3.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(specs.router)
app.include_router(apps.router)
app.include_router(exports.router)
app.include_router(publishing.router)
app.include_router(jobs.router)
app.include_router(job_detail.router)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str]:
    """Liveness endpoint; does not disclose filesystem paths or secret configuration."""
    return {"status": "ok", "service": "android-app-factory-api"}
