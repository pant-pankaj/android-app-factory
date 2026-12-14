"""Per-app Google Play listing metadata and publishing asset storage."""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AppProject
from app.security import require_api_token
from app.settings import settings

router = APIRouter(prefix="/api/apps", tags=["publishing assets"], dependencies=[Depends(require_api_token)])

ROLES = {"app_icon", "feature_graphic", "phone_screenshot", "tablet_screenshot", "other"}
MIME_EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
MAX_ASSET_BYTES = 15 * 1024 * 1024


class ListingMetadata(BaseModel):
    title: str = Field(default="", max_length=30)
    short_description: str = Field(default="", max_length=80)
    full_description: str = Field(default="", max_length=4000)
    category: str = Field(default="", max_length=80)
    default_language: str = Field(default="en-US", max_length=20)
    developer_name: str = Field(default="", max_length=100)
    support_email: str = Field(default="", max_length=254)
    website: str = Field(default="", max_length=500)
    privacy_policy_url: str = Field(default="", max_length=500)


class AssetUpload(BaseModel):
    role: Literal["app_icon", "feature_graphic", "phone_screenshot", "tablet_screenshot", "other"]
    filename: str = Field(min_length=1, max_length=180)
    mime_type: Literal["image/png", "image/jpeg", "image/webp"]
    content_base64: str = Field(min_length=1, max_length=21_000_000)


def _app_dir(app_id: str) -> Path:
    root = (Path(settings.data_root).resolve() / "publishing" / app_id).resolve()
    base = (Path(settings.data_root).resolve() / "publishing").resolve()
    if not root.is_relative_to(base):
        raise HTTPException(status_code=400, detail="Invalid app asset location")
    root.mkdir(parents=True, exist_ok=True)
    return root


def _read_metadata(folder: Path) -> dict:
    path = folder / "store-listing.json"
    if not path.is_file():
        return ListingMetadata().model_dump()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return ListingMetadata.model_validate(data).model_dump()
    except (OSError, ValueError):
        raise HTTPException(status_code=500, detail="Stored store-listing metadata is invalid")


def _inventory(folder: Path) -> list[dict]:
    result = []
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.name != "store-listing.json":
            try:
                role, original = path.name.split("__", 1)
            except ValueError:
                role, original = "other", path.name
            result.append({"id": path.name, "role": role, "filename": original,
                           "size_bytes": path.stat().st_size, "url": None})
    return result


@router.get("/{app_id}/publishing")
def get_publishing(app_id: str, db: Session = Depends(get_db)) -> dict:
    if db.get(AppProject, app_id) is None:
        raise HTTPException(status_code=404, detail="App not found")
    folder = _app_dir(app_id)
    return {"metadata": _read_metadata(folder), "assets": _inventory(folder)}


@router.put("/{app_id}/publishing/metadata")
def save_metadata(app_id: str, payload: ListingMetadata, db: Session = Depends(get_db)) -> dict:
    if db.get(AppProject, app_id) is None:
        raise HTTPException(status_code=404, detail="App not found")
    folder = _app_dir(app_id)
    (folder / "store-listing.json").write_text(
        json.dumps(payload.model_dump(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {"saved": True, "metadata": payload.model_dump()}


@router.post("/{app_id}/publishing/assets")
def upload_asset(app_id: str, payload: AssetUpload, db: Session = Depends(get_db)) -> dict:
    if db.get(AppProject, app_id) is None:
        raise HTTPException(status_code=404, detail="App not found")
    try:
        content = base64.b64decode(payload.content_base64, validate=True)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Asset content is not valid base64") from exc
    if not content or len(content) > MAX_ASSET_BYTES:
        raise HTTPException(status_code=413, detail="Each image must be between 1 byte and 15 MB")
    signatures = {"image/png": b"\\x89PNG\\r\\n\\x1a\\n", "image/jpeg": b"\\xff\\xd8\\xff", "image/webp": b"RIFF"}
    if not content.startswith(signatures[payload.mime_type]) or (payload.mime_type == "image/webp" and content[8:12] != b"WEBP"):
        raise HTTPException(status_code=415, detail="Image content does not match its declared PNG, JPEG or WebP type")
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(payload.filename).name).strip(".-")[:100] or "asset"
    folder = _app_dir(app_id)
    prefix = payload.role + "__"
    if payload.role in {"app_icon", "feature_graphic"}:
        for old in folder.glob(prefix + "*"):
            old.unlink(missing_ok=True)
    destination = folder / f"{prefix}{safe_name}"
    destination.write_bytes(content)
    return {"saved": True, "asset": {"id": destination.name, "role": payload.role,
            "filename": safe_name, "size_bytes": len(content)}}


@router.delete("/{app_id}/publishing/assets/{asset_id}")
def delete_asset(app_id: str, asset_id: str, db: Session = Depends(get_db)) -> dict:
    if db.get(AppProject, app_id) is None:
        raise HTTPException(status_code=404, detail="App not found")
    if Path(asset_id).name != asset_id or "__" not in asset_id:
        raise HTTPException(status_code=400, detail="Invalid asset identifier")
    target = _app_dir(app_id) / asset_id
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Asset not found")
    target.unlink()
    return {"deleted": True}
