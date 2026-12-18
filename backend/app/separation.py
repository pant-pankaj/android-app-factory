"""Checks that a client's app carries nothing that ties it to you or to another client."""

from __future__ import annotations

import io
import zipfile
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AppProject
from app.settings import settings

TEXT_SUFFIXES = {
    ".kt", ".kts", ".java", ".gradle", ".xml", ".json", ".yaml", ".yml", ".properties",
    ".dart", ".cs", ".csproj", ".xaml", ".razor", ".js", ".ts", ".html", ".css", ".md",
    ".txt", ".plist", ".pro", ".cfg", ".ini", ".env", ".config",
}
MAX_SCANNED_FILE = 1024 * 1024
SKIPPED_PARTS = {".git", "build", "bin", "obj", ".dart_tool", "node_modules", ".gradle"}
CERTIFICATE_FIELDS = {
    "certificate_common_name": "certificate name",
    "certificate_organization": "certificate organisation",
}  # department/city are left out on purpose: values like "Development" or "Pune" are common


def owner_identifiers() -> list[str]:
    return [item.strip() for item in settings.factory_owner_identifiers.split(",") if len(item.strip()) >= 3]


def _package_prefix(package_id: str) -> str:
    return ".".join(package_id.lower().split(".")[:2])


def _norm(value: str | None) -> str:
    return " ".join((value or "").lower().split())


def compare_with_other_apps(db: Session, project: AppProject) -> list[dict]:
    """Flag details this app shares with apps that belong to a different client."""
    findings: list[dict] = []
    others = db.scalars(select(AppProject).where(AppProject.id != project.id)).unique().all()
    for other in others:
        if project.owner_user_id and other.owner_user_id == project.owner_user_id:
            continue  # same client: sharing details is expected
        label = f"{other.name} ({other.owner_display_name or 'no client assigned'})"
        if project.source_repository and project.source_repository == other.source_repository:
            findings.append({"level": "error", "message": f"Uses the same source repository as {label}."})
        if project.certificate_fingerprint_sha256 and (
            project.certificate_fingerprint_sha256 == other.certificate_fingerprint_sha256
        ):
            findings.append({"level": "error", "message": f"Has the same signing certificate as {label}."})
        prefix = _package_prefix(project.package_id)
        if prefix.count(".") == 1 and prefix == _package_prefix(other.package_id):
            findings.append({
                "level": "warning",
                "message": f"Package ID starts with '{prefix}', like {label}. Use the client's own domain.",
            })
        for field, name in CERTIFICATE_FIELDS.items():
            mine = _norm(getattr(project, field))
            if mine and mine == _norm(getattr(other, field)):
                findings.append({
                    "level": "warning",
                    "message": f"Same {name} '{getattr(project, field)}' as {label}.",
                })
    return findings


def scan_source(source_zip: bytes, identifiers: list[str]) -> tuple[list[dict], int]:
    """Search the app's source files for your own details. Returns findings and files scanned."""
    if not identifiers:
        return [], 0
    needles = [(item, item.lower()) for item in identifiers]
    hits: dict[str, list[str]] = {}
    scanned = 0
    with zipfile.ZipFile(io.BytesIO(source_zip)) as archive:
        for info in archive.infolist():
            path = PurePosixPath(info.filename)
            parts = path.parts[1:]  # GitHub zipballs wrap everything in one top folder
            if info.is_dir() or info.file_size > MAX_SCANNED_FILE or not parts:
                continue
            if SKIPPED_PARTS & set(parts) or path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            if parts == (".github", "workflows", "android-build.yml"):
                continue  # the factory's own build workflow, not part of the app
            try:
                text = archive.read(info).decode("utf-8", errors="ignore").lower()
            except (zipfile.BadZipFile, OSError):
                continue
            scanned += 1
            for original, needle in needles:
                if needle in text:
                    hits.setdefault(original, []).append("/".join(parts))
    findings = [
        {
            "level": "error",
            "message": f"Your detail '{value}' appears in {len(files)} file(s): "
                       + ", ".join(files[:5]) + (" …" if len(files) > 5 else ""),
        }
        for value, files in hits.items()
    ]
    return findings, scanned
