from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.github_actions import GitHubActions, GitHubIntegrationError, repository_name
from app.models import AppProject, BuildJob
from app.schemas import BuildJobCreate, BuildJobRead
from app.security import require_api_token
from app.settings import settings

router = APIRouter(
    prefix="/api/apps/{app_id}/jobs",
    tags=["build jobs"],
    dependencies=[Depends(require_api_token)],
)


@router.post("", response_model=BuildJobRead, status_code=status.HTTP_202_ACCEPTED)
def enqueue_build(app_id: str, payload: BuildJobCreate, db: Session = Depends(get_db)) -> BuildJob:
    project = db.get(AppProject, app_id)
    if project is None:
        raise HTTPException(status_code=404, detail="App not found")
    if not project.source_repository:
        raise HTTPException(status_code=409, detail="App has no GitHub source repository")
    task = "assembleRelease" if payload.build_type == "apk" else "bundleRelease"
    try:
        full_name = repository_name(project.source_repository)
        github = GitHubActions()
        try:
            branch = project.github_default_branch or github.get_repository(full_name).get("default_branch", "main")
            sha, workflow_url = github.dispatch(full_name, branch, payload.build_type)
        finally:
            github.close()
    except GitHubIntegrationError as exc:
        raise HTTPException(status_code=502, detail=f"GitHub build dispatch failed: {exc}") from exc

    job = BuildJob(
        app_id=app_id,
        status="queued",
        build_type=payload.build_type,
        requested_task=task,
        source_revision=sha,
        github_run_url=workflow_url,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("", response_model=list[BuildJobRead])
def list_jobs(app_id: str, db: Session = Depends(get_db)) -> list[BuildJob]:
    if db.get(AppProject, app_id) is None:
        raise HTTPException(status_code=404, detail="App not found")
    jobs = list(
        db.scalars(
            select(BuildJob).where(BuildJob.app_id == app_id).order_by(BuildJob.created_at.desc())
        ).all()
    )
    for job in jobs:
        _sync_job(job, db)
    return jobs


def _sync_job(job: BuildJob, db: Session) -> None:
    project = job.app
    if not project or not project.source_repository or job.status in {"succeeded", "cancelled"}:
        return
    # Recover historical jobs that were linked to a same-commit run of the
    # opposite build type (for example an APK run attached to an AAB request).
    if job.status == "failed":
        if job.error_message != "GitHub workflow succeeded but no downloadable artifact was found":
            return
        job.github_run_id = None
        job.github_artifact_id = None
        job.artifact_path = None
        job.error_message = None
        job.status = "queued"
    try:
        full_name = repository_name(project.source_repository)
        github = GitHubActions()
        try:
            if not job.github_run_id:
                run = github.latest_run(full_name, project.github_default_branch or "main", job.source_revision or "", job.build_type)
                if not run:
                    return
                job.github_run_id = int(run["id"])
                job.github_run_url = run.get("html_url") or job.github_run_url
            run = github.run(full_name, job.github_run_id)
            status_value = run.get("status")
            conclusion = run.get("conclusion")
            if status_value == "in_progress":
                job.status = "building"
                job.started_at = job.started_at or datetime.now(timezone.utc)
            elif status_value == "queued" or status_value == "requested" or status_value == "waiting":
                job.status = "queued"
            elif status_value == "completed":
                if conclusion == "success":
                    artifacts = github.artifacts(full_name, job.github_run_id)
                    matching = [a for a in artifacts if not a.get("expired") and a.get("name", "").startswith(f"android-{job.build_type}-")]
                    if not matching:
                        job.status = "failed"
                        job.error_message = "GitHub workflow succeeded but no downloadable artifact was found"
                    else:
                        artifact = matching[0]
                        job.github_artifact_id = int(artifact["id"])
                        output = github.download_artifact(
                            full_name,
                            job.github_artifact_id,
                            Path(settings.artifact_root) / job.id,
                        )
                        job.artifact_path = str(output)
                        job.status = "succeeded"
                else:
                    job.status = "cancelled" if conclusion == "cancelled" else "failed"
                    job.error_message = f"GitHub Actions concluded: {conclusion or 'unknown'}"
                job.finished_at = datetime.now(timezone.utc)
            db.commit()
        finally:
            github.close()
    except (GitHubIntegrationError, OSError, ValueError, KeyError) as exc:
        job.error_message = f"GitHub status sync error: {str(exc)[:300]}"
        db.commit()
