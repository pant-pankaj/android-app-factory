import json
import re
import tempfile
from pathlib import Path
from uuid import uuid4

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
from app.signing import SigningError, ensure_signing_identity

router = APIRouter(prefix="/api/apps", tags=["apps"], dependencies=[Depends(require_api_token)])


@router.get("", response_model=list[AppRead])
def list_apps(db: Session = Depends(get_db)) -> list[AppProject]:
    return list(db.scalars(select(AppProject).order_by(AppProject.created_at.desc())).all())


def _repository_slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", name.strip()).strip(".-").lower()
    return (slug[:70] or "android-app") + "-" + uuid4().hex[:8]


@router.post("", response_model=AppRead, status_code=status.HTTP_201_CREATED)
def create_app(payload: AppCreate, db: Session = Depends(get_db)) -> AppProject:
    if not settings.keystore_master_key_b64:
        raise HTTPException(status_code=503, detail="KEYSTORE_MASTER_KEY_B64 is not configured on the factory server")
    project = AppProject(**payload.model_dump())
    db.add(project)
    try:
        db.flush()
        vault = KeystoreVault(settings.keystore_vault_root, settings.keystore_master_key_b64)
        certificate_subject = {
            "common_name": project.certificate_common_name,
            "organization": project.certificate_organization,
            "organizational_unit": project.certificate_organizational_unit,
            "city": project.certificate_city,
            "state": project.certificate_state,
            "country": project.certificate_country,
        }
        with tempfile.TemporaryDirectory(prefix="aaf-provision-") as temp:
            ensure_signing_identity(
                project.id, vault, settings.keytool_executable, Path(temp),
                certificate_subject=certificate_subject,
            )
        signing = json.loads(vault.retrieve(project.id))
        metadata = signing.get("certificate_metadata") or {}
        project.signing_key_alias = signing.get("key_alias")
        project.certificate_fingerprint_sha256 = metadata.get("certificate_fingerprint_sha256")
        project.certificate_serial_number = metadata.get("certificate_serial_number")
        project.certificate_validity_days = metadata.get("certificate_validity_days", 10000)

        github = GitHubActions()
        try:
            if project.source_repository:
                full_name = repository_name(project.source_repository)
                repo = github.get_repository(full_name)
                if repo.get("visibility") != "private":
                    raise GitHubIntegrationError("Android app source repositories must be private")
                branch = repo.get("default_branch") or "main"
            else:
                repo_name = _repository_slug(payload.name)
                full_name, branch = github.generate_android_repository(
                    repo_name, payload.package_id, payload.description or payload.name
                )
                project.source_repository = f"https://github.com/{full_name}"
            github.install_workflow(repository_name(project.source_repository), branch)
            github.provision_secrets(repository_name(project.source_repository), signing)
        finally:
            github.close()
        project.github_default_branch = branch
        project.signing_key_ref = f"keystores/{project.id}.jks.enc"
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An app with this package ID already exists") from exc
    except (GitHubIntegrationError, SigningError, OSError, ValueError, KeyError) as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=f"App provisioning failed: {exc}") from exc
    db.refresh(project)
    return project


@router.get("/{app_id}", response_model=AppRead)
def get_app(app_id: str, db: Session = Depends(get_db)) -> AppProject:
    project = db.get(AppProject, app_id)
    if project is None:
        raise HTTPException(status_code=404, detail="App not found")
    return project
