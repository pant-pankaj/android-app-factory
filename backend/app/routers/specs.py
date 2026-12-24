"""Specification-first app creation: brief -> draft spec -> checks -> approval.

An approved specification is required before the Factory generates a new repository
(see routers/apps.py). Drafts can be revised until they are approved.
"""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AppSpec, User
from app.security import Principal, require_admin
from app.specs import consistency, difference
from app.specs.brief import ClientBrief
from app.specs.decide import TECHNOLOGIES, SpecError, build_spec
from app.specs.render import render_documents

router = APIRouter(prefix="/api/specs", tags=["specs"])
SAMPLES = Path(__file__).resolve().parent.parent / "specs" / "samples"


class SpecDraft(BaseModel):
    brief: ClientBrief
    technology_override: str | None = Field(default=None, max_length=24)
    override_reason: str | None = Field(default=None, max_length=1000)
    owner_user_id: str | None = Field(default=None, max_length=36)


class SpecApprove(BaseModel):
    acknowledgements: dict[str, str] = Field(default_factory=dict)


def _earlier(db: Session, record: AppSpec) -> list[dict]:
    rows = db.scalars(select(AppSpec).where(AppSpec.id != record.id, AppSpec.status.in_(("approved", "used")))).all()
    out = []
    for row in rows:
        same = bool(record.owner_user_id and row.owner_user_id == record.owner_user_id) or (
            row.client_name.strip().lower() == record.client_name.strip().lower())
        out.append({"id": row.id, "app_name": row.app_name, "client": row.client_name,
                    "same_client": same, "spec": json.loads(row.spec_json)})
    return out


def documents_for(record: AppSpec, context: dict | None = None) -> dict[str, str]:
    spec = json.loads(record.spec_json)
    base = {"status": record.status,
            "approved_at": record.approved_at.strftime("%Y-%m-%d") if record.approved_at else None,
            "approved_by": record.approved_by}
    return render_documents(spec, {**base, **(context or {})})


def evaluate(db: Session, record: AppSpec) -> dict:
    spec = json.loads(record.spec_json)
    docs = documents_for(record)
    return {
        "consistency": consistency.report(spec, docs),
        "difference": difference.findings(spec, _earlier(db, record)),
        "documents": docs,
    }


def _read(db: Session, record: AppSpec) -> dict:
    spec = json.loads(record.spec_json)
    result = evaluate(db, record)
    return {
        "id": record.id,
        "status": record.status,
        "app_name": record.app_name,
        "client_name": record.client_name,
        "owner_user_id": record.owner_user_id,
        "technology": record.technology,
        "recommended_technology": spec["technology"]["recommended"],
        "override_reason": record.override_reason,
        "summary": {
            "technology": spec["technology"]["label"],
            "pattern": spec["architecture"]["pattern"],
            "navigation": spec["architecture"]["navigation"]["pattern"],
            "data_strategy": spec["architecture"]["data_strategy"]["name"],
            "dependencies": [
                {"id": d["id"], "need": d["need"], "status": d["status"], "packages": [p["name"] for p in d["packages"]]}
                for d in spec["dependencies"]],
            "permissions": [p["name"] for p in spec["permissions"]],
            "primary_color": spec["design"]["color"].get("light", spec["design"]["color"].get("dark"))["primary"],
            "personality": spec["design"]["personality"],
            "screens": [s["title"] for s in spec["screens"]],
        },
        "brief": json.loads(record.brief_json),
        "acknowledgements": json.loads(record.acknowledgements_json or "{}"),
        "approved_by": record.approved_by,
        "approved_at": record.approved_at,
        "app_id": record.app_id,
        "created_at": record.created_at,
        **result,
    }


def _apply(record: AppSpec, payload: SpecDraft, db: Session) -> None:
    if payload.owner_user_id:
        owner = db.get(User, payload.owner_user_id)
        if owner is None or owner.role != "client":
            raise HTTPException(status_code=422, detail="Choose an existing client account")
    if payload.technology_override and payload.technology_override not in TECHNOLOGIES:
        raise HTTPException(status_code=422, detail="Unknown technology")
    try:
        spec = build_spec(payload.brief, payload.technology_override, payload.override_reason)
    except SpecError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record.app_name = payload.brief.app_name
    record.client_name = payload.brief.client_name
    record.owner_user_id = payload.owner_user_id
    record.technology = spec["technology"]["choice"]
    record.brief_json = payload.brief.model_dump_json()
    record.spec_json = json.dumps(spec)
    record.technology_override = payload.technology_override
    record.override_reason = payload.override_reason if payload.technology_override else None
    record.acknowledgements_json = None


def _get(db: Session, spec_id: str) -> AppSpec:
    record = db.get(AppSpec, spec_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Specification not found")
    return record


@router.get("/samples")
def list_samples(_: Principal = Depends(require_admin)) -> list[dict]:
    """Example briefs (two contrasting clients) to start from."""
    out = []
    for path in sorted(SAMPLES.glob("*.json")):
        if path.stem == "smoke":
            continue
        out.append({"key": path.stem, "brief": json.loads(path.read_text(encoding="utf-8"))})
    return out


@router.get("")
def list_specs(db: Session = Depends(get_db), _: Principal = Depends(require_admin)) -> list[dict]:
    rows = db.scalars(select(AppSpec).order_by(AppSpec.created_at.desc())).all()
    return [{"id": r.id, "app_name": r.app_name, "client_name": r.client_name, "technology": r.technology,
             "status": r.status, "app_id": r.app_id, "created_at": r.created_at} for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_spec(payload: SpecDraft, db: Session = Depends(get_db), _: Principal = Depends(require_admin)) -> dict:
    record = AppSpec(status="draft")
    _apply(record, payload, db)
    db.add(record)
    db.commit()
    db.refresh(record)
    return _read(db, record)


@router.get("/{spec_id}")
def get_spec(spec_id: str, db: Session = Depends(get_db), _: Principal = Depends(require_admin)) -> dict:
    return _read(db, _get(db, spec_id))


@router.put("/{spec_id}")
def update_spec(spec_id: str, payload: SpecDraft, db: Session = Depends(get_db),
                _: Principal = Depends(require_admin)) -> dict:
    record = _get(db, spec_id)
    if record.status != "draft":
        raise HTTPException(status_code=409, detail="Only a draft can be changed; start a new draft instead")
    _apply(record, payload, db)
    db.commit()
    db.refresh(record)
    return _read(db, record)


@router.post("/{spec_id}/approve")
def approve_spec(spec_id: str, payload: SpecApprove, db: Session = Depends(get_db),
                 principal: Principal = Depends(require_admin)) -> dict:
    record = _get(db, spec_id)
    if record.status != "draft":
        raise HTTPException(status_code=409, detail="This specification is already approved")
    result = evaluate(db, record)
    if not result["consistency"]["ok"]:
        raise HTTPException(status_code=422, detail={"message": "The specification files disagree with each other",
                                                     "problems": result["consistency"]["problems"]})
    missing = [f for f in result["difference"]
               if len((payload.acknowledgements.get(f["id"]) or "").strip()) < 15]
    if missing:
        raise HTTPException(status_code=422, detail={
            "message": "Give a reason (15+ characters) for each close match, or change the brief",
            "findings": missing})
    record.acknowledgements_json = json.dumps(
        {f["id"]: {"app_name": f["app_name"], "shared": f["shared"], "reason": payload.acknowledgements[f["id"]].strip()}
         for f in result["difference"]})
    record.status = "approved"
    record.approved_by = principal.username
    record.approved_at = datetime.now(UTC)
    db.commit()
    db.refresh(record)
    return _read(db, record)


@router.get("/{spec_id}/download")
def download_spec(spec_id: str, db: Session = Depends(get_db), _: Principal = Depends(require_admin)) -> Response:
    record = _get(db, spec_id)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in documents_for(record).items():
            archive.writestr(f"spec/{name}", text)
    slug = "".join(c if c.isalnum() else "-" for c in record.app_name.lower()).strip("-") or "app"
    return Response(buffer.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{slug}-spec.zip"'})
