"""Per-client visibility: administrators see every app, clients only their own."""

from fastapi import HTTPException
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models import AppProject, BuildJob
from app.security import Principal


def visible_apps(principal: Principal) -> Select:
    query = select(AppProject)
    if not principal.is_admin:
        query = query.where(AppProject.owner_user_id == principal.user_id)
    return query


def app_or_404(db: Session, app_id: str, principal: Principal) -> AppProject:
    project = db.get(AppProject, app_id)
    # A client gets the same 404 for another client's app as for a missing one.
    if project is None or (not principal.is_admin and project.owner_user_id != principal.user_id):
        raise HTTPException(status_code=404, detail="App not found")
    return project


def job_or_404(db: Session, job_id: str, principal: Principal) -> BuildJob:
    job = db.get(BuildJob, job_id)
    if job is None or (not principal.is_admin and (job.app is None or job.app.owner_user_id != principal.user_id)):
        raise HTTPException(status_code=404, detail="Build job not found")
    return job
