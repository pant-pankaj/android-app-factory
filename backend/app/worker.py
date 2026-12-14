"""Opt-in Windows build worker.

Only exact GitHub repositories in BUILD_ALLOWED_REPOSITORIES may be executed.
Run this process under a dedicated, restricted Windows account and isolated host.
"""
import logging
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import select, update

from app.database import SessionLocal
from app.keystore_vault import KeystoreVault
from app.models import AppProject, BuildJob
from app.settings import settings
from app.signing import (
    SigningError,
    ensure_signing_identity,
    remove_signing_material,
    verify_release_signature,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("android_factory.worker")


def _allowed_repository(url: str | None) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() not in {"github.com", "www.github.com"}
        or parsed.query
        or parsed.fragment
    ):
        return False
    path_parts = parsed.path.strip("/").removesuffix(".git").split("/")
    if len(path_parts) != 2 or not all(path_parts):
        return False
    normalized = "/".join(path_parts).lower()
    allowed = {
        item.strip().lower()
        for item in settings.build_allowed_repositories.split(",")
        if item.strip()
    }
    return normalized in allowed


def _run(command: list[str], *, cwd: Path, env: dict[str, str], timeout: int) -> None:
    completed = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        shell=False,
    )
    if completed.returncode != 0:
        # Do not log full Gradle output; it may contain user-controlled or sensitive values.
        tail = (completed.stderr or completed.stdout or "No diagnostic output")[-1200:]
        logger.error("Build command failed (exit %s): %s", completed.returncode, tail)
        raise RuntimeError(f"Build command failed with exit code {completed.returncode}")


def _claim_one() -> str | None:
    with SessionLocal() as db:
        job = db.scalar(
            select(BuildJob)
            .where(BuildJob.status == "queued")
            .order_by(BuildJob.created_at.asc())
            .limit(1)
        )
        if job is None:
            return None
        now = datetime.now(timezone.utc)
        result = db.execute(
            update(BuildJob)
            .where(BuildJob.id == job.id, BuildJob.status == "queued")
            .values(status="building", started_at=now, error_message=None)
        )
        db.commit()
        return job.id if result.rowcount == 1 else None


def _finish(job_id: str, status: str, *, error: str | None = None, artifact: str | None = None) -> None:
    with SessionLocal() as db:
        job = db.get(BuildJob, job_id)
        if job is None:
            return
        job.status = status
        job.error_message = error
        job.artifact_path = artifact
        job.finished_at = datetime.now(timezone.utc)
        db.commit()


def process_job(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.get(BuildJob, job_id)
        if job is None:
            return
        app = db.get(AppProject, job.app_id)
        if app is None:
            _finish(job_id, "failed", error="App project no longer exists")
            return
        job_data = {
            "app_id": app.id,
            "package_id": app.package_id,
            "source_repository": app.source_repository,
            "task": job.requested_task,
            "build_type": job.build_type,
        }

    if not _allowed_repository(job_data["source_repository"]):
        _finish(
            job_id,
            "failed",
            error="Source repository is not on BUILD_ALLOWED_REPOSITORIES. No untrusted Gradle code was executed.",
        )
        return

    root = Path(settings.build_work_root).resolve()
    workspace = root / job_id
    try:
        workspace.mkdir(parents=True, exist_ok=False)
        source_dir = workspace / "source"
        _run(
            [settings.git_executable, "clone", "--depth", "1", "--", job_data["source_repository"], str(source_dir)],
            cwd=workspace,
            env=os.environ.copy(),
            timeout=settings.build_clone_timeout_seconds,
        )
        wrapper = source_dir / ("gradlew.bat" if os.name == "nt" else "gradlew")
        if not wrapper.is_file():
            raise RuntimeError("Repository does not contain a Gradle wrapper")
        if os.name != "nt":
            raise RuntimeError("The configured Android build worker is intended for Windows")

        keytool = shutil.which(settings.keytool_executable) or settings.keytool_executable
        vault = KeystoreVault(settings.keystore_vault_root, settings.keystore_master_key_b64)
        _, signing_env = ensure_signing_identity(
            job_data["app_id"], vault, keytool, workspace
        )
        with SessionLocal() as db:
            app_record = db.get(AppProject, job_data["app_id"])
            if app_record is not None and not app_record.signing_key_ref:
                app_record.signing_key_ref = f"keystores/{job_data['app_id']}.jks.enc"
                db.commit()
        env = os.environ.copy()
        env.update(signing_env)
        env["ANDROID_HOME"] = settings.android_sdk_root
        env["ANDROID_SDK_ROOT"] = settings.android_sdk_root
        env["AAF_APPLICATION_ID"] = job_data["package_id"]
        _run(
            [str(wrapper), "--no-daemon", "--stacktrace", job_data["task"]],
            cwd=source_dir,
            env=env,
            timeout=settings.build_timeout_seconds,
        )

        expected = (
            source_dir / "app" / "build" / "outputs" / "bundle" / "release" / "app-release.aab"
            if job_data["build_type"] == "aab"
            else source_dir / "app" / "build" / "outputs" / "apk" / "release" / "app-release.apk"
        )
        if not expected.is_file():
            raise RuntimeError("Gradle completed but the expected release artifact was not found")
        apksigner = shutil.which(settings.apksigner_executable) or settings.apksigner_executable
        verify_release_signature(
            expected, job_data["build_type"], keytool, apksigner, signing_env
        )
        artifact_root = Path(settings.artifact_root).resolve() / job_data["app_id"]
        artifact_root.mkdir(parents=True, exist_ok=True)
        artifact = artifact_root / f"{job_id}{expected.suffix}"
        shutil.copy2(expected, artifact)
        _finish(job_id, "succeeded", artifact=str(artifact))
    except subprocess.TimeoutExpired:
        _finish(job_id, "failed", error="Build process exceeded the configured timeout")
    except (OSError, RuntimeError, SigningError, ValueError) as exc:
        logger.exception("Build job %s failed", job_id)
        _finish(job_id, "failed", error=str(exc)[:1000])
    finally:
        remove_signing_material(workspace)
        shutil.rmtree(workspace, ignore_errors=True)


def run_forever() -> None:
    if not settings.build_worker_enabled:
        raise SystemExit("Build worker is disabled. Set BUILD_WORKER_ENABLED=true to opt in.")
    if not settings.keystore_master_key_b64:
        raise SystemExit("KEYSTORE_MASTER_KEY_B64 must be configured before enabling the worker.")
    Path(settings.build_work_root).mkdir(parents=True, exist_ok=True)
    while True:
        job_id = _claim_one()
        if job_id is None:
            time.sleep(settings.build_poll_seconds)
            continue
        logger.info("Processing build job %s", job_id)
        process_job(job_id)


if __name__ == "__main__":
    run_forever()
