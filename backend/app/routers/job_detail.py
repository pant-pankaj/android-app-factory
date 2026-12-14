from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import BuildJob
from app.schemas import BuildJobRead
from app.security import require_api_token

router = APIRouter(prefix="/api/jobs", tags=["build jobs"], dependencies=[Depends(require_api_token)])


@router.get("/{job_id}", response_model=BuildJobRead)
def get_job(job_id: str, db: Session = Depends(get_db)) -> BuildJob:
    job = db.get(BuildJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Build job not found")
    return job
