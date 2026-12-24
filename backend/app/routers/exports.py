"""Authenticated, per-project client handover exports.

Exports use an ordinary, unencrypted ZIP for compatibility with Windows Explorer,
Windows 7+ and common ZIP utilities. Private signing material is opt-in.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Literal
from uuid import uuid4
from xml.etree import ElementTree

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.access import app_or_404
from app.database import get_db
from app.distinctness import build_profile, compare_with_registered_apps
from app.github_actions import GitHubActions, GitHubIntegrationError, repository_name
from app.keystore_vault import KeystoreVault, KeystoreVaultError
from app.models import AppProject, AppSpec, BuildJob
from app.repo_check import spec_problems
from app.repo_files import RepoFiles
from app.routers.specs import documents_for
from app.security import Principal, current_principal, require_admin
from app.separation import compare_with_other_apps, owner_identifiers, scan_source
from app.settings import settings

router = APIRouter(prefix="/api/apps", tags=["client exports"])

EXPORT_OPTIONS = {
    "source_code", "build_artifacts", "signing_keystore", "signing_credentials",
    "signing_pkcs12", "client_signing_package", "public_certificate", "project_documentation",
    "visual_assets", "publishing_assets", "build_inventory",
}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico", ".gif", ".avif"}


def _is_visual_asset(path: PurePosixPath) -> bool:
    """Include raster/vector images and Android XML launcher-icon resources."""
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return True
    parts = [part.lower() for part in path.parts]
    return suffix == ".xml" and any(
        part == "res" and index + 1 < len(parts)
        and (parts[index + 1].startswith("mipmap") or parts[index + 1].startswith("drawable"))
        for index, part in enumerate(parts)
    )


class ExportRequest(BaseModel):
    assets: list[Literal[
        "source_code", "build_artifacts", "signing_keystore", "signing_credentials",
        "signing_pkcs12", "client_signing_package", "public_certificate", "project_documentation",
        "visual_assets", "publishing_assets", "build_inventory"
    ]] = Field(default_factory=list)
    passphrase: str | None = Field(default=None, max_length=256)
    complete_package: bool = False


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip(".-")
    return (cleaned or "android-app")[:80]


def _add_bytes(archive: zipfile.ZipFile, name: str, data: bytes) -> None:
    archive.writestr(name, data)


def _certificate_info(keytool: str, keystore: Path, bundle: dict) -> tuple[bytes, str]:
    env = os.environ.copy()
    env["AAF_EXPORT_STOREPASS"] = bundle["store_password"]
    common = [
        keytool, "-keystore", str(keystore), "-storepass:env", "AAF_EXPORT_STOREPASS",
        "-alias", bundle["key_alias"],
    ]
    details = subprocess.run(
        [*common[:1], "-list", "-v", *common[1:]],
        env=env, capture_output=True, text=True, timeout=60, check=False,
    )
    if details.returncode != 0:
        raise ValueError("Unable to inspect the stored signing certificate")
    pem = subprocess.run(
        [*common[:1], "-exportcert", "-rfc", *common[1:]],
        env=env, capture_output=True, text=True, timeout=60, check=False,
    )
    if pem.returncode != 0 or "BEGIN CERTIFICATE" not in pem.stdout:
        raise ValueError("Unable to export the public signing certificate")
    return pem.stdout.encode("ascii"), details.stdout + details.stderr


def _keytool_sha256(keytool: str, keystore: Path, store_password: str,
                    store_type: str, alias: str) -> str:
    """Read a certificate fingerprint without putting passwords in process arguments."""
    env = os.environ.copy()
    env["AAF_EXPORT_STOREPASS"] = store_password
    env.pop("JAVA_TOOL_OPTIONS", None)
    result = subprocess.run(
        [keytool, "-list", "-v", "-keystore", str(keystore),
         "-storetype", store_type, "-storepass:env", "AAF_EXPORT_STOREPASS",
         "-alias", alias],
        env=env, capture_output=True, text=True, timeout=60, check=False,
    )
    if result.returncode != 0 or "PrivateKeyEntry" not in result.stdout:
        raise ValueError("Unable to verify the exported private-key entry")
    match = re.search(
        r"(?im)^\s*SHA-?256(?:\s+digest)?:\s*([0-9A-F:]{32,})",
        result.stdout,
    )
    if not match:
        match = re.search(r"(?im)SHA256:\s*([0-9A-F:]{32,})", result.stdout)
    if not match:
        raise ValueError("Unable to read the exported certificate SHA-256 fingerprint")
    return match.group(1).replace(":", "").upper()


def _convert_jks_to_pkcs12(keytool: str, source: Path, bundle: dict,
                           destination: Path) -> bytes:
    """Convert the existing JKS private-key entry; never generate a replacement identity."""
    env = os.environ.copy()
    env["AAF_EXPORT_STOREPASS"] = bundle["store_password"]
    env["AAF_EXPORT_KEYPASS"] = bundle["key_password"]
    env["AAF_EXPORT_DESTPASS"] = bundle["store_password"]
    env.pop("JAVA_TOOL_OPTIONS", None)
    result = subprocess.run(
        [
            keytool, "-importkeystore",
            "-srckeystore", str(source),
            "-srcstoretype", str(bundle.get("store_type") or "JKS"),
            "-srcstorepass:env", "AAF_EXPORT_STOREPASS",
            "-srcalias", bundle["key_alias"],
            "-srckeypass:env", "AAF_EXPORT_KEYPASS",
            "-destkeystore", str(destination),
            "-deststoretype", "PKCS12",
            "-deststorepass:env", "AAF_EXPORT_DESTPASS",
            "-destkeypass:env", "AAF_EXPORT_DESTPASS",
            "-destalias", bundle["key_alias"],
            "-noprompt",
        ],
        env=env, capture_output=True, text=True, timeout=120, check=False,
    )
    if result.returncode != 0 or not destination.is_file():
        raise ValueError("Unable to convert the existing JKS entry to PKCS#12")
    source_fingerprint = _keytool_sha256(
        keytool, source, bundle["store_password"],
        str(bundle.get("store_type") or "JKS"), bundle["key_alias"],
    )
    converted_fingerprint = _keytool_sha256(
        keytool, destination, bundle["store_password"], "PKCS12", bundle["key_alias"],
    )
    if source_fingerprint != converted_fingerprint:
        raise ValueError("PKCS#12 conversion failed certificate fingerprint verification")
    return destination.read_bytes()


def _sanitized_source_archive(source_zip: bytes) -> tuple[bytes, list[str]]:
    """Repackage source while excluding common local secrets and generated build output."""
    import io
    blocked_dirs = {".git", ".gradle", ".idea", "__pycache__", "node_modules", "build"}
    blocked_names = {"local.properties", "id_rsa", "id_ed25519", "credentials.json"}
    blocked_suffixes = {".jks", ".keystore", ".p12", ".pfx", ".pem", ".key"}
    output = io.BytesIO()
    excluded = []
    total = 0
    with zipfile.ZipFile(io.BytesIO(source_zip)) as source, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            if item.is_dir():
                continue
            path = PurePosixPath(item.filename)
            parts = [part.lower() for part in path.parts]
            name = path.name.lower()
            mode = (item.external_attr >> 16) & 0o170000
            if (any(part in blocked_dirs for part in parts) or name in blocked_names
                    or name == ".env" or name.startswith((".env.", "service-account"))
                    or path.suffix.lower() in blocked_suffixes
                    or mode == 0o120000):
                excluded.append(item.filename)
                continue
            total += item.file_size
            if total > 1024 * 1024 * 1024:
                raise ValueError("Source repository expands beyond the 1 GB handover limit")
            target.writestr(item.filename, source.read(item))
    return output.getvalue(), excluded


def _source_facts(source_zip: bytes) -> dict:
    facts = {"technologies": [], "build_files": [], "image_assets": [], "permissions": [], "dependencies": []}
    try:
        with zipfile.ZipFile(__import__("io").BytesIO(source_zip)) as source:
            files = [i for i in source.infolist() if not i.is_dir()]
            names = [i.filename for i in files]
            lowered = [n.lower() for n in names]
            if any(n.endswith(".csproj") for n in lowered):
                facts["technologies"].append(".NET project detected (inspect project file to confirm MAUI)")
            if any(n.endswith("pubspec.yaml") for n in lowered):
                facts["technologies"].append("Flutter / Dart")
            if any(n.endswith("package.json") for n in lowered):
                facts["technologies"].append("JavaScript / Node.js project")
            if any(n.endswith(("build.gradle", "build.gradle.kts")) for n in lowered):
                facts["technologies"].append("Android Gradle project")
            if any(n.endswith("settings.gradle.kts") for n in lowered):
                facts["technologies"].append("Gradle Kotlin DSL")
            if any(n.endswith("settings.gradle") for n in lowered):
                facts["technologies"].append("Gradle Groovy DSL")
            facts["build_files"] = [n for n in names if n.lower().endswith((
                ".csproj", "pubspec.yaml", "package.json", "build.gradle", "build.gradle.kts",
                "settings.gradle", "settings.gradle.kts", "gradle.properties", "pom.xml"
            ))][:200]
            facts["image_assets"] = [
                n for n in names if _is_visual_asset(PurePosixPath(n))
            ][:1000]
            for item in files:
                low = item.filename.lower()
                if low.endswith("androidmanifest.xml"):
                    try:
                        root = ElementTree.fromstring(source.read(item))
                        for node in root:
                            if node.tag.endswith("uses-permission"):
                                permission = node.attrib.get("{http://schemas.android.com/apk/res/android}name")
                                if permission:
                                    facts["permissions"].append(permission)
                    except ElementTree.ParseError:
                        continue
                if low.endswith(("build.gradle", "build.gradle.kts", "pubspec.yaml", "package.json", ".csproj")):
                    snippet = source.read(item).decode("utf-8", "replace")[:12000]
                    for line in snippet.splitlines():
                        stripped = line.strip()
                        if any(marker in stripped.lower() for marker in (
                            "implementation(", "api(", "implementation ", "packageReference",
                            "dependencies:", "flutter:", "react-native"
                        )):
                            facts["dependencies"].append(f"{item.filename}: {stripped[:240]}")
    except zipfile.BadZipFile:
        raise ValueError("GitHub returned an invalid source archive")
    facts["technologies"] = list(dict.fromkeys(facts["technologies"]))
    facts["permissions"] = sorted(set(facts["permissions"]))
    facts["dependencies"] = facts["dependencies"][:300]
    return facts


def _spec_handover(db: Session, project: AppProject) -> tuple[list[str], dict[str, str]]:
    """The approved specification this app was generated from: a handover section and its files."""
    record = db.get(AppSpec, project.spec_id) if project.spec_id else None
    if record is None:
        return [], {}
    spec = json.loads(record.spec_json)
    docs = documents_for(record, {"package_id": project.package_id, "repository": project.source_repository})
    section = [
        "", "## Specification", "",
        f"- Built from approved specification `{record.id}` (approved by {record.approved_by or 'unknown'}"
        + (f" on {record.approved_at.date().isoformat()}" if record.approved_at else "") + ").",
        f"- Technology: {spec['technology']['label']}"
        + (f" (chosen by the Factory team: {record.override_reason})" if record.override_reason else " (chosen from the brief)") + ".",
        f"- minSdk {spec['release']['min_sdk']}, targetSdk {spec['release']['target_sdk']}; release gates: {', '.join(spec['release']['gates'])}.",
        "- The eight specification files are in `documentation/spec/` and at the root of the app's repository.",
    ]
    return section, docs


def _handover_document(project: AppProject, bundle: dict, cert_details: str | None,
                       facts: dict | None, jobs: list[BuildJob], spec_section: list[str] | None = None) -> str:
    lines = [
        f"# Client Application Handover — {project.name}", "",
        f"- Application: **{project.name}**",
        f"- Package ID: `{project.package_id}`",
        f"- Internal project ID: `{project.id}`",
        f"- Description: {project.description or 'Not provided'}",
        f"- Source repository: {project.source_repository or 'Not configured'}",
        f"- Default branch: {project.github_default_branch or 'Not recorded'}",
        f"- Export generated (UTC): {datetime.now(UTC).isoformat()}",
        "", "## Technology and build configuration", "",
    ]
    if facts:
        lines += [
            f"- Detected technologies: {', '.join(facts['technologies']) or 'Not conclusively detected'}",
            "- Detection is based on repository files; verify the project files for the authoritative stack.",
            "", "### Build and dependency files",
            *[f"- `{x}`" for x in facts["build_files"]],
            "", "### Detected dependency declarations",
            *([f"- {x}" for x in facts["dependencies"]] or ["- No dependency declarations detected."]),
            "", "### Android permissions",
            *([f"- `{x}`" for x in facts["permissions"]] or ["- No AndroidManifest permissions detected."]),
            "", "### Image assets (icons, screenshots and other artwork)",
            *([f"- `{x}`" for x in facts["image_assets"]] or ["- No image assets detected in the repository."]),
        ]
    else:
        lines.append("- Source inventory was not selected for this export.")
    lines += spec_section or []
    lines += [
        "", "## Signing identity", "",
        "- Keystore format: " + str(bundle.get("store_type", "Unknown")),
        "- Key alias: `" + str(bundle.get("key_alias", "Unknown")) + "`",
        "- Key algorithm/size and validity: see `signing/certificate-details.txt`.",
        "- Public certificate: included only when selected.",
        "- The keystore is the existing per-project signing identity; export does not regenerate or rotate it.",
        "- Store and key passwords are included in the unencrypted archive only when the signing credentials option is explicitly selected.",
        "", "## Build history", "",
    ]
    if jobs:
        lines += [
            f"- {j.build_type.upper()} | {j.status} | job `{j.id}` | revision `{j.source_revision or 'not recorded'}`"
            for j in jobs
        ]
    else:
        lines.append("- No build jobs recorded.")
    lines += [
        "", "## Publishing and ownership notes", "",
        "- The client should publish using its own authorized Google Play Console account.",
        "- This export does not create, verify or modify a Play Console account.",
        "- For new releases, preserve the same upload key unless an intentional, documented key reset/rotation is performed through the appropriate platform process.",
        "- Google Play App Signing may use a Google-managed app-signing key distinct from this upload key.",
        "", "## Security", "",
        "- This is a standard unencrypted ZIP for broad compatibility. Anyone with the file can read its contents.",
        "- The archive may contain a private signing key and signing passwords. Transfer it through a trusted channel and store it securely.",
        "- Do not upload the keystore, passwords, API tokens or private credentials to a public repository.",
        "- Source image files are copied from the repository; verify which assets are final app icons and which are screenshots before publishing.",
        "", "## Scope and verification", "",
        "- This document records information detected or stored by Android App Factory at export time.",
        "- Missing client legal/contact information is not invented; add verified client details to the project records before client handover.",
        "- Dependency and permission inventories are technical inventories, not a guarantee of Google Play policy compliance.",
    ]
    return "\n".join(lines) + "\n"


@router.post("/{app_id}/export")
def export_client_package(
    app_id: str, payload: ExportRequest, db: Session = Depends(get_db),
    principal: Principal = Depends(current_principal),
) -> FileResponse:
    project = app_or_404(db, app_id, principal)
    selected = set(EXPORT_OPTIONS - {"signing_keystore", "signing_credentials", "signing_pkcs12", "client_signing_package"} if payload.complete_package else payload.assets)
    if "client_signing_package" in selected:
        selected.update({"signing_keystore", "signing_credentials", "public_certificate", "project_documentation"})
    if "signing_pkcs12" in selected:
        selected.update({"signing_credentials", "public_certificate"})
    if "signing_credentials" in selected:
        selected.add("signing_keystore")
    if not selected:
        raise HTTPException(status_code=422, detail="Select at least one export category")
    if ("source_code" in selected or "visual_assets" in selected) and not project.source_repository:
        raise HTTPException(status_code=409, detail="This app has no source repository")
    if ({"signing_keystore", "signing_credentials", "signing_pkcs12", "client_signing_package", "public_certificate", "project_documentation"} & selected) and not settings.keystore_master_key_b64:
        raise HTTPException(status_code=503, detail="Keystore vault is not configured")
    root = Path(settings.artifact_root).resolve()
    export_dir = root / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    output_path = export_dir / f"{_safe_name(project.package_id)}-{uuid4().hex[:10]}-handover.zip"
    github = None
    try:
        bundle = None
        if {"signing_keystore", "signing_credentials", "signing_pkcs12", "client_signing_package", "public_certificate", "project_documentation"} & selected:
            vault = KeystoreVault(settings.keystore_vault_root, settings.keystore_master_key_b64)
            raw_bundle = json.loads(vault.retrieve(project.id))
            if not isinstance(raw_bundle, dict) or "keystore_b64" not in raw_bundle:
                raise ValueError("Stored signing bundle is invalid")
            bundle = raw_bundle

        source_zip = None
        if project.source_repository and ({"source_code", "visual_assets", "project_documentation"} & selected):
            full_name = repository_name(project.source_repository)
            github = GitHubActions()
            source_zip = github.download_source_archive(full_name, project.github_default_branch or "main")

        facts = _source_facts(source_zip) if source_zip else None
        safe_source_zip, excluded_source_files = _sanitized_source_archive(source_zip) if source_zip and "source_code" in selected else (None, [])
        jobs = list(db.scalars(select(BuildJob).where(BuildJob.app_id == app_id).order_by(BuildJob.created_at.desc())).all())
        cert_details = None
        pem = None
        jks_bytes = None
        pkcs12_bytes = None
        if bundle and ({"signing_keystore", "signing_pkcs12", "public_certificate", "project_documentation"} & selected):
            jks_bytes = base64.b64decode(bundle["keystore_b64"], validate=True)
            with tempfile.TemporaryDirectory(prefix="aaf-export-") as work:
                temp_keystore = Path(work) / "client-upload-key.jks"
                temp_keystore.write_bytes(jks_bytes)
                if {"public_certificate", "project_documentation"} & selected:
                    pem, cert_details = _certificate_info(settings.keytool_executable, temp_keystore, bundle)
                if "signing_pkcs12" in selected:
                    temp_pkcs12 = Path(work) / "client-upload-key.p12"
                    pkcs12_bytes = _convert_jks_to_pkcs12(
                        settings.keytool_executable, temp_keystore, bundle, temp_pkcs12
                    )

        with zipfile.ZipFile(
            output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            manifest = {
                "application": project.name, "package_id": project.package_id, "app_id": project.id,
                "selected_assets": sorted(selected), "generated_at_utc": datetime.now(UTC).isoformat(),
                "archive_encryption": "none (standard ZIP for broad compatibility)", "source_repository": project.source_repository,
            }
            _add_bytes(archive, "EXPORT-MANIFEST.json", json.dumps(manifest, indent=2).encode())
            _add_bytes(archive, "READ-ME-FIRST.txt", (
                "ANDROID APP FACTORY — CLIENT HANDOVER\n"
                "This is a standard, unencrypted ZIP archive (DEFLATE).\n"
                "It can be opened with Windows File Explorer (including Windows 7 and later), WinRAR, 7-Zip and other standard ZIP tools.\n"
                "No archive password is used. Anyone who receives this ZIP can read its contents.\n"
                "Source code: source-code/; builds: build-artifacts/; signing: signing/; documents: documentation/.\n"
                "Private signing keystore and credentials are excluded from Complete Package by default. Select them explicitly only when needed, and transfer/store that ZIP securely.\n"
            ).encode())
            if source_zip and "source_code" in selected:
                import io
                with zipfile.ZipFile(io.BytesIO(safe_source_zip)) as source:
                    for item in source.infolist():
                        if item.is_dir():
                            continue
                        normalized = PurePosixPath(item.filename)
                        relative_parts = normalized.parts[1:] if len(normalized.parts) > 1 else normalized.parts
                        if not relative_parts or ".." in relative_parts:
                            continue
                        _add_bytes(archive, "source-code/" + "/".join(relative_parts), source.read(item))
                note = "Sensitive/local files omitted from this handover:\n" + ("\n".join(excluded_source_files) if excluded_source_files else "None detected.") + "\n"
                _add_bytes(archive, "source-code/EXCLUDED-FILES-SECURITY-NOTE.txt", note.encode())
            if source_zip and "visual_assets" in selected:
                import io
                with zipfile.ZipFile(io.BytesIO(source_zip)) as source:
                    for item in source.infolist():
                        if item.is_dir() or not _is_visual_asset(PurePosixPath(item.filename)):
                            continue
                        normalized = PurePosixPath(item.filename)
                        if ".." in normalized.parts:
                            continue
                        relative_parts = normalized.parts[1:] if len(normalized.parts) > 1 else normalized.parts
                        if not relative_parts:
                            continue
                        _add_bytes(archive, "visual-assets/" + "/".join(relative_parts), source.read(item))
                asset_names = [
                    "visual-assets/" + "/".join(
                        PurePosixPath(item.filename).parts[1:]
                        if len(PurePosixPath(item.filename).parts) > 1
                        else PurePosixPath(item.filename).parts
                    )
                    for item in source.infolist()
                    if not item.is_dir() and _is_visual_asset(PurePosixPath(item.filename))
                    and ".." not in PurePosixPath(item.filename).parts
                ]
                inventory = (
                    "VISUAL ASSET INVENTORY\\n"
                    "These are files found in the app's GitHub source repository.\\n"
                    "Android launcher icon XML resources are included alongside image files.\\n"
                    "Google Play listing screenshots are not fabricated; add real screenshots of the finished app UI to the repository before export.\\n\\n"
                    + ("\\n".join(asset_names) if asset_names else "No supported icon, image, or screenshot files were found in the repository.")
                    + "\\n"
                )
                _add_bytes(archive, "visual-assets/ASSET-INVENTORY.txt", inventory.encode())
            if "publishing_assets" in selected:
                publishing_dir = (Path(settings.data_root).resolve() / "publishing" / project.id).resolve()
                publishing_root = (Path(settings.data_root).resolve() / "publishing").resolve()
                if publishing_dir.is_relative_to(publishing_root) and publishing_dir.is_dir():
                    for item in publishing_dir.iterdir():
                        if not item.is_file() or item.is_symlink():
                            continue
                        if item.name == "store-listing.json":
                            _add_bytes(archive, "publishing-assets/metadata/store-listing.json", item.read_bytes())
                        elif "__" in item.name:
                            role, filename_part = item.name.split("__", 1)
                            if role not in {"app_icon", "feature_graphic", "phone_screenshot", "tablet_screenshot", "other"}:
                                role = "other"
                            safe_filename = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(filename_part).name)[:100]
                            _add_bytes(archive, f"publishing-assets/{role}/{safe_filename}", item.read_bytes())
                else:
                    _add_bytes(archive, "publishing-assets/README.txt", b"No Play Store listing metadata or uploaded publishing assets have been saved for this app yet.\\n")
            if "build_artifacts" in selected:
                artifact_root = Path(settings.artifact_root).resolve()
                for job in jobs:
                    if job.status != "succeeded" or not job.artifact_path:
                        continue
                    path = Path(job.artifact_path).resolve()
                    if path.is_relative_to(artifact_root) and path.is_file() and path.suffix.lower() in {".apk", ".aab"}:
                        _add_bytes(archive, f"build-artifacts/{job.build_type}/{job.id}{path.suffix.lower()}", path.read_bytes())
            if bundle and "signing_keystore" in selected and jks_bytes is not None:
                _add_bytes(archive, "signing/client-upload-key.jks", jks_bytes)
            if bundle and "signing_pkcs12" in selected and pkcs12_bytes is not None:
                _add_bytes(archive, "signing/client-upload-key.p12", pkcs12_bytes)
            if bundle and "signing_credentials" in selected:
                credentials = (
                    "ANDROID APP FACTORY — SIGNING CREDENTIALS\n"
                    "CONFIDENTIAL: contains private signing credentials.\n\n"
                    f"Application ID: {project.package_id}\n"
                    f"JKS keystore file: signing/client-upload-key.jks\n"
                    f"JKS store type: {bundle.get('store_type', 'JKS')}\n"
                    f"JKS store password: {bundle['store_password']}\n"
                    f"JKS key password: {bundle['key_password']}\n"
                    f"Key alias: {bundle.get('key_alias', '')}\n"
                    + (
                        "PKCS#12 file: signing/client-upload-key.p12\n"
                        f"PKCS#12 store password: {bundle['store_password']}\n"
                        f"PKCS#12 key password: {bundle['store_password']}\n"
                        "PKCS#12 uses the JKS store password for both store and key protection; original JKS passwords are unchanged.\n"
                        if "signing_pkcs12" in selected else ""
                    )
                )
                _add_bytes(archive, "signing/PRIVATE-SIGNING-CREDENTIALS.txt", credentials.encode())
            if pem and "public_certificate" in selected:
                _add_bytes(archive, "signing/upload-certificate.pem", pem)
            if bundle and "client_signing_package" in selected:
                guide = (
                    "CLIENT SIGNING PACKAGE — FUTURE RELEASES\n\n"
                    f"Application ID: {project.package_id}\n"
                    f"Key alias: {bundle.get('key_alias', '')}\n\n"
                    "Default: use client-upload-key.jks with store type JKS and the JKS store password, "
                    "key password, and alias in PRIVATE-SIGNING-CREDENTIALS.txt.\n\n"
                    "Optional: client-upload-key.p12 is a genuine PKCS#12 conversion of the same key. "
                    "Its store and key passwords are both the original JKS store password.\n\n"
                    "For every future release, keep the same application ID and signing key, and increase "
                    "the Android versionCode. Do not regenerate the key. Build the release AAB from the "
                    "client-owned source project and upload it through the client's own Play Console.\n\n"
                    "Keep the keystore and credentials private and backed up. The ZIP itself is not encrypted.\n"
                )
                _add_bytes(archive, "signing/README-FUTURE-BUILDS.txt", guide.encode())
                _add_bytes(archive, "signing/signing-config.properties", (
                    "storeFile=client-upload-key.jks\n"
                    "storeType=JKS\n"
                    "keyAlias=" + str(bundle.get("key_alias", "")) + "\n"
                    "storePassword=<read from PRIVATE-SIGNING-CREDENTIALS.txt>\n"
                    "keyPassword=<read from PRIVATE-SIGNING-CREDENTIALS.txt>\n"
                ).encode())
            if cert_details and "project_documentation" in selected:
                _add_bytes(archive, "signing/certificate-details.txt", cert_details.encode())
            if "project_documentation" in selected:
                spec_section, spec_docs = _spec_handover(db, project)
                document = _handover_document(project, bundle or {}, cert_details, facts, jobs, spec_section)
                _add_bytes(archive, "documentation/CLIENT-HANDOVER.md", document.encode())
                for name, text in spec_docs.items():
                    _add_bytes(archive, f"documentation/spec/{name}", text.encode())
                _add_bytes(archive, "documentation/TECHNICAL-INVENTORY.json", json.dumps(facts or {}, indent=2).encode())
                _add_bytes(archive, "documentation/BUILD-HISTORY.json", json.dumps([
                    {"job_id": j.id, "type": j.build_type, "status": j.status, "revision": j.source_revision,
                     "created_at": j.created_at.isoformat() if j.created_at else None,
                     "finished_at": j.finished_at.isoformat() if j.finished_at else None}
                    for j in jobs
                ], indent=2).encode())
            if "build_inventory" in selected:
                checksums = []
                for job in jobs:
                    if job.status == "succeeded" and job.artifact_path and Path(job.artifact_path).resolve().is_relative_to(Path(settings.artifact_root).resolve()) and Path(job.artifact_path).is_file():
                        file_path = Path(job.artifact_path)
                        checksums.append({"job_id": job.id, "file": file_path.name,
                                          "sha256": hashlib.sha256(file_path.read_bytes()).hexdigest()})
                _add_bytes(archive, "documentation/ARTIFACT-CHECKSUMS.json", json.dumps(checksums, indent=2).encode())
    except (GitHubIntegrationError, KeystoreVaultError, OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=502, detail=f"Client export could not be created: {str(exc)[:240]}") from exc
    finally:
        if github:
            github.close()
    # Validate archive structure before sending it to the browser.
    try:
        with zipfile.ZipFile(output_path, "r") as check:
            names = set(check.namelist())
            if not {"EXPORT-MANIFEST.json", "READ-ME-FIRST.txt"}.issubset(names):
                raise ValueError("Generated handover archive is missing its required index files")
            if check.testzip() is not None:
                raise ValueError("Generated handover archive failed integrity validation")
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError) as exc:
        output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="Generated handover archive failed integrity validation") from exc

    filename = f"{_safe_name(project.package_id)}-client-handover.zip"
    return FileResponse(
        output_path, media_type="application/zip", filename=filename,
        background=BackgroundTask(lambda: output_path.unlink(missing_ok=True)),
    )


@router.get("/{app_id}/separation-check")
def separation_check(
    app_id: str, db: Session = Depends(get_db), principal: Principal = Depends(require_admin)
) -> dict:
    """Run before exporting: your details, another client's, or content copied from another app?"""
    project = app_or_404(db, app_id, principal)
    findings = compare_with_other_apps(db, project)
    identifiers = owner_identifiers()
    scanned = 0
    notes = []
    if project.source_repository:
        github = GitHubActions()
        try:
            source_zip = github.download_source_archive(
                repository_name(project.source_repository), project.github_default_branch or "main"
            )
        except GitHubIntegrationError as exc:
            raise HTTPException(status_code=502, detail=f"Could not download the source to scan: {exc}") from exc
        finally:
            github.close()
        source_findings, scanned = scan_source(source_zip, identifiers)
        findings.extend(source_findings)
        files = RepoFiles.from_zip(source_zip)
        findings.extend({"level": "warning", "message": item} for item in spec_problems(files))
        project.source_profile = json.dumps(build_profile(files))
        db.commit()
        copied, unknown = compare_with_registered_apps(db, project)
        findings.extend(copied)
        if unknown:
            notes.append(
                f"{unknown} other app(s) could not be compared yet. Run this check on them once to include them."
            )
    if not identifiers:
        notes.append(
            "Add FACTORY_OWNER_IDENTIFIERS (your email, domain, name) to the server settings "
            "to also scan the app's code for your personal details."
        )
    if not project.owner_user_id:
        notes.append("This app is not assigned to a client yet.")
    return {"findings": findings, "notes": notes, "files_scanned": scanned, "ok": not findings}
