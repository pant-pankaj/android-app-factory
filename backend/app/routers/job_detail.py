from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.access import job_or_404
from app.database import get_db
from app.models import BuildJob
from app.routers.jobs import _sync_job
from app.schemas import BuildJobRead
from app.security import Principal, current_principal
from app.settings import settings

router = APIRouter(prefix="/api/jobs", tags=["build jobs"])


@router.get("/{job_id}", response_model=BuildJobRead)
def get_job(
    job_id: str, db: Session = Depends(get_db), principal: Principal = Depends(current_principal)
) -> BuildJob:
    job = job_or_404(db, job_id, principal)
    _sync_job(job, db)
    db.refresh(job)
    return job


@router.get("/{job_id}/artifact")
def download_artifact(
    job_id: str, db: Session = Depends(get_db), principal: Principal = Depends(current_principal)
) -> FileResponse:
    job = job_or_404(db, job_id, principal)
    _sync_job(job, db)
    db.refresh(job)
    if job.status != "succeeded" or not job.artifact_path:
        raise HTTPException(status_code=409, detail="Build artifact is not available yet")

    artifact_root = Path(settings.artifact_root).resolve()
    artifact_path = Path(job.artifact_path).resolve()
    if not artifact_path.is_relative_to(artifact_root) or not artifact_path.is_file():
        raise HTTPException(status_code=404, detail="Build artifact not found")

    suffix = artifact_path.suffix.lower()
    if suffix not in {".apk", ".aab"}:
        raise HTTPException(status_code=404, detail="Unsupported artifact type")
    return FileResponse(
        path=artifact_path,
        filename=f"{job.app_id}-{job.id}{suffix}",
        media_type="application/vnd.android.package-archive" if suffix == ".apk" else "application/octet-stream",
    )
