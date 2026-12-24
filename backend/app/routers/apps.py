import json
import re
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.access import app_or_404, visible_apps
from app.database import get_db
from app.github_actions import GitHubActions, GitHubIntegrationError, repository_name
from app.keystore_vault import KeystoreVault
from app.models import AppProject, AppSpec, User
from app.routers.specs import documents_for
from app.schemas import AppCreate, AppRead, OwnerAssign
from app.security import Principal, current_principal, require_admin
from app.settings import settings
from app.signing import SigningError, ensure_signing_identity
from app.specs.render import render_readme

router = APIRouter(prefix="/api/apps", tags=["apps"])


@router.get("", response_model=list[AppRead])
def list_apps(
    db: Session = Depends(get_db), principal: Principal = Depends(current_principal)
) -> list[AppProject]:
    return list(db.scalars(visible_apps(principal).order_by(AppProject.created_at.desc())).unique().all())


def _repository_slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", name.strip()).strip(".-").lower()
    return (slug[:70] or "android-app") + "-" + uuid4().hex[:8]


@router.post("", response_model=AppRead, status_code=status.HTTP_201_CREATED)
def create_app(
    payload: AppCreate, db: Session = Depends(get_db), _: Principal = Depends(require_admin)
) -> AppProject:
    if payload.owner_user_id:
        owner = db.get(User, payload.owner_user_id)
        if owner is None or owner.role != "client":
            raise HTTPException(status_code=422, detail="Choose an existing client account")
    spec_record = _approved_spec(db, payload)
    technology = spec_record.technology if spec_record else (payload.technology or "native")
    if not settings.keystore_master_key_b64:
        raise HTTPException(status_code=503, detail="KEYSTORE_MASTER_KEY_B64 is not configured on the factory server")
    project = AppProject(**payload.model_dump(exclude={"technology", "spec_id"}), technology=technology,
                         spec_id=spec_record.id if spec_record else None)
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
            spec = json.loads(spec_record.spec_json) if spec_record else None
            documents = (documents_for(spec_record, {"package_id": payload.package_id}) if spec_record else None)
            if project.source_repository:
                full_name = repository_name(project.source_repository)
                repo = github.get_repository(full_name)
                if repo.get("visibility") != "private":
                    raise GitHubIntegrationError("Android app source repositories must be private")
                branch = repo.get("default_branch") or "main"
                if documents:
                    github.add_spec_documents(full_name, branch, documents)
            else:
                repo_name = _repository_slug(payload.name)
                full_name, branch = github.generate_android_repository(
                    repo_name, payload.package_id, payload.description or spec["app"]["purpose"],
                    technology=technology, app_name=payload.name, spec=spec,
                    documents={**{f"spec/{n}": t for n, t in documents.items()}, "README.md": render_readme(spec)},
                )
                project.source_repository = f"https://github.com/{full_name}"
            full_name = repository_name(project.source_repository)
            github.install_workflow(full_name, branch, technology)
            github.provision_app_variables(full_name, payload.package_id, payload.name)
            github.provision_secrets(full_name, signing)
        finally:
            github.close()
        project.github_default_branch = branch
        project.signing_key_ref = f"keystores/{project.id}.jks.enc"
        if spec_record:
            spec_record.status = "used"
            spec_record.app_id = project.id
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An app with this package ID already exists") from exc
    except (GitHubIntegrationError, SigningError, OSError, ValueError, KeyError) as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=f"App provisioning failed: {exc}") from exc
    db.refresh(project)
    return project


def _approved_spec(db: Session, payload: AppCreate) -> AppSpec | None:
    """New repositories are generated only from an approved, unused specification."""
    if not payload.spec_id:
        if not payload.source_repository:
            raise HTTPException(
                status_code=422,
                detail="New apps start from their own approved specification. Draft and approve one first.",
            )
        return None
    record = db.get(AppSpec, payload.spec_id)
    if record is None:
        raise HTTPException(status_code=422, detail="Specification not found")
    if record.status == "used":
        raise HTTPException(status_code=409, detail="This specification already produced an app; each app needs its own")
    if record.status != "approved":
        raise HTTPException(status_code=422, detail="Approve the specification before creating the app")
    if payload.technology and payload.technology != record.technology:
        raise HTTPException(status_code=422, detail=f"The approved specification chose {record.technology}")
    if payload.name.strip() != record.app_name.strip():
        raise HTTPException(status_code=422, detail=f"App name must match the specification ('{record.app_name}')")
    if record.owner_user_id and payload.owner_user_id != record.owner_user_id:
        raise HTTPException(status_code=422, detail="Assign the app to the client named in its specification")
    return record


@router.get("/{app_id}", response_model=AppRead)
def get_app(
    app_id: str, db: Session = Depends(get_db), principal: Principal = Depends(current_principal)
) -> AppProject:
    return app_or_404(db, app_id, principal)


@router.put("/{app_id}/owner", response_model=AppRead)
def assign_owner(
    app_id: str, payload: OwnerAssign, db: Session = Depends(get_db),
    principal: Principal = Depends(require_admin),
) -> AppProject:
    """Assign an existing app to a client account (or back to administrators only)."""
    project = app_or_404(db, app_id, principal)
    if payload.owner_user_id:
        owner = db.get(User, payload.owner_user_id)
        if owner is None or owner.role != "client":
            raise HTTPException(status_code=422, detail="Choose an existing client account")
    project.owner_user_id = payload.owner_user_id
    db.commit()
    db.refresh(project)
    return project
