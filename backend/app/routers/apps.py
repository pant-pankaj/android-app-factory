import json
import re
import tempfile
import zipfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import starters
from app.access import app_or_404, visible_apps
from app.database import get_db
from app.distinctness import build_profile
from app.github_actions import GitHubActions, GitHubIntegrationError, repository_name
from app.keystore_vault import KeystoreVault
from app.models import AppProject, AppSpec, User
from app.repo_check import check_repository
from app.repo_files import RepoFiles
from app.routers.specs import documents_for
from app.schemas import AppCreate, AppRead, OwnerAssign, RepositoryCheck
from app.security import Principal, current_principal, require_admin
from app.settings import settings
from app.signing import SigningError, ensure_signing_identity
from app.specs import spec_files
from app.specs.consistency import check_project
from app.specs.render import render_readme
from app.specs.tokens import TEXT_MIN, ensure_contrast
from app.starters.common import Look

router = APIRouter(prefix="/api/apps", tags=["apps"])


@router.get("", response_model=list[AppRead])
def list_apps(
    db: Session = Depends(get_db), principal: Principal = Depends(current_principal)
) -> list[AppProject]:
    return list(db.scalars(visible_apps(principal).order_by(AppProject.created_at.desc())).unique().all())


def _repository_slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", name.strip()).strip(".-").lower()
    return (slug[:70] or "android-app") + "-" + uuid4().hex[:8]


def _inspect(source_repository: str, technology: str, package_id: str) -> tuple[RepoFiles, dict]:
    """Download an existing repository and check it against what the factory needs."""
    github = GitHubActions()
    try:
        full_name = repository_name(source_repository)
        repo = github.get_repository(full_name)
        if repo.get("visibility") != "private":
            raise GitHubIntegrationError("Android app source repositories must be private")
        archive = github.download_source_archive(full_name, repo.get("default_branch") or "main")
    finally:
        github.close()
    files = RepoFiles.from_zip(archive)
    return files, check_repository(files, technology, package_id)


@router.post("/check-repository")
def check_existing_repository(
    payload: RepositoryCheck, _: Principal = Depends(require_admin)
) -> dict[str, list[str]]:
    """Dry run for registering an existing repository; changes nothing."""
    try:
        return _inspect(payload.source_repository, payload.technology, payload.package_id.strip())[1]
    except (GitHubIntegrationError, zipfile.BadZipFile) as exc:
        raise HTTPException(status_code=502, detail=f"Could not check the repository: {exc}") from exc


def _new_repository_files(payload: AppCreate, technology: str, spec_record: AppSpec | None) -> dict[str, str]:
    """The app's own specification files, plus a buildable project when asked for.

    From an approved specification, the eight files are the linked ones the Factory derived from
    the client's brief, and the project (on unless switched off) is generated from that same
    specification and checked against it. From a hand-written brief, the files carry the brief's
    answers and the optional scaffold is one screen in the brief's colours.
    """
    starter = starters.get(technology)
    if spec_record is not None:
        spec = json.loads(spec_record.spec_json)
        docs = documents_for(spec_record, {"package_id": payload.package_id})
        files = {(".factory/spec.json" if name == "spec.json" else name): text for name, text in docs.items()}
        if payload.include_scaffold is not False:
            project = starter.files(payload.package_id, payload.name, spec=spec)
            problems = check_project(spec, project)
            if problems:
                raise HTTPException(status_code=500, detail="Generated project does not match its specification: "
                                    + "; ".join(problems))
            files |= project
            files.setdefault("README.md", render_readme(spec))
        return files
    files = spec_files(payload.name, payload.package_id, starter.LABEL, payload.brief)
    if payload.include_scaffold:
        background = payload.brief.background_color or Look.background
        # The scaffold draws the app name in the brand colour; keep it readable (WCAG AA) on the background.
        primary = ensure_contrast((payload.brief.primary_color or Look.primary).upper(), background.upper(), TEXT_MIN)
        look = Look(primary=primary, background=background)
        files |= starter.files(payload.package_id, payload.name, look)
    return files


def _approved_spec(db: Session, payload: AppCreate) -> AppSpec | None:
    """An app generated from a specification needs that specification approved and unused."""
    if not payload.spec_id:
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
    if payload.source_repository:
        try:
            files, result = _inspect(payload.source_repository, technology, payload.package_id)
        except (GitHubIntegrationError, zipfile.BadZipFile) as exc:
            raise HTTPException(status_code=502, detail=f"App provisioning failed: {exc}") from exc
        if result["problems"]:
            raise HTTPException(
                status_code=422,
                detail="This repository is not ready to register. " + " ".join(result["problems"]),
            )
    else:
        files = RepoFiles.from_mapping(_new_repository_files(payload, technology, spec_record))
    project = AppProject(
        **payload.model_dump(exclude={"brief", "include_scaffold", "technology"}),
        technology=technology,
        source_profile=json.dumps(build_profile(files)),
    )
    if payload.brief and not project.description:
        project.description = payload.brief.purpose
    if spec_record and not project.description:
        project.description = json.loads(spec_record.spec_json)["app"]["purpose"]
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
                branch = github.get_repository(full_name).get("default_branch") or "main"
            else:
                repo_name = _repository_slug(payload.name)
                full_name, branch = github.generate_android_repository(
                    repo_name, project.description or payload.name, files.text,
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
