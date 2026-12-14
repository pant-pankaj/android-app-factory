from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AppProject, BuildJob
from app.schemas import BuildJobCreate, BuildJobRead
from app.security import require_api_token

router = APIRouter(
    prefix="/api/apps/{app_id}/jobs",
    tags=["build jobs"],
    dependencies=[Depends(require_api_token)],
)


@router.post("", response_model=BuildJobRead, status_code=status.HTTP_202_ACCEPTED)
def enqueue_build(app_id: str, payload: BuildJobCreate, db: Session = Depends(get_db)) -> BuildJob:
    if db.get(AppProject, app_id) is None:
        raise HTTPException(status_code=404, detail="App not found")
    task = payload.requested_task or (
        "assembleRelease" if payload.build_type == "apk" else "bundleRelease"
    )
    job = BuildJob(app_id=app_id, build_type=payload.build_type, requested_task=task)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("", response_model=list[BuildJobRead])
def list_jobs(app_id: str, db: Session = Depends(get_db)) -> list[BuildJob]:
    if db.get(AppProject, app_id) is None:
        raise HTTPException(status_code=404, detail="App not found")
    return list(
        db.scalars(
            select(BuildJob).where(BuildJob.app_id == app_id).order_by(BuildJob.created_at.desc())
        ).all()
    )
