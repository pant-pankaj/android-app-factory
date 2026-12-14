import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.github_actions import GitHubActions, GitHubIntegrationError, repository_name
from app.keystore_vault import KeystoreVault
from app.models import AppProject
from app.schemas import AppCreate, AppRead
from app.security import require_api_token
from app.settings import settings
from app.signing import SigningError, ensure_signing_identity, remove_signing_material

router = APIRouter(prefix="/api/apps", tags=["apps"], dependencies=[Depends(require_api_token)])


@router.get("", response_model=list[AppRead])
def list_apps(db: Session = Depends(get_db)) -> list[AppProject]:
    return list(db.scalars(select(AppProject).order_by(AppProject.created_at.desc())).all())


@router.post("", response_model=AppRead, status_code=status.HTTP_201_CREATED)
def create_app(payload: AppCreate, db: Session = Depends(get_db)) -> AppProject:
    if not payload.source_repository:
        raise HTTPException(
            status_code=422,
            detail="A private GitHub Android project repository is required before app registration.",
        )
    try:
        full_name = repository_name(payload.source_repository)
    except GitHubIntegrationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    project = AppProject(**payload.model_dump())
    db.add(project)
    try:
        db.flush()
        if not settings.keystore_master_key_b64:
            raise GitHubIntegrationError("KEYSTORE_MASTER_KEY_B64 is not configured on the factory server")
        vault = KeystoreVault(settings.keystore_vault_root, settings.keystore_master_key_b64)
        work_root = Path(settings.build_work_root) / project.id
        try:
            with tempfile.TemporaryDirectory(prefix="aaf-provision-", dir=work_root.parent) as temp:
                _, credentials = ensure_signing_identity(
                    project.id, vault, settings.keytool_executable, Path(temp)
                )
                signing = json.loads(vault.retrieve(project.id))
                signing["keystore_b64"] = signing["keystore_b64"]
            github = GitHubActions()
            try:
                branch, _ = github.prepare_repository(full_name, signing)
            finally:
                github.close()
            project.github_default_branch = branch
            project.signing_key_ref = f"keystores/{project.id}.jks.enc"
        finally:
            remove_signing_material(work_root)
        db.commit()
    except (GitHubIntegrationError, SigningError, OSError, ValueError) as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=f"App provisioning failed: {exc}") from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An app with this package ID already exists") from exc
    db.refresh(project)
    return project


@router.get("/{app_id}", response_model=AppRead)
def get_app(app_id: str, db: Session = Depends(get_db)) -> AppProject:
    project = db.get(AppProject, app_id)
    if project is None:
        raise HTTPException(status_code=404, detail="App not found")
    return project
