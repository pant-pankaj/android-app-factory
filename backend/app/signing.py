"""Create and load one encrypted Android signing identity per app."""
import base64
import json
import os
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.keystore_vault import KeystoreVault, KeystoreVaultError


class SigningError(RuntimeError):
    pass


def _secret() -> str:
    # 256 bits of entropy; URL-safe text avoids shell and environment encoding issues.
    return secrets.token_urlsafe(32)


def ensure_signing_identity(
    app_id: str,
    vault: KeystoreVault,
    keytool: str,
    work_root: Path,
) -> tuple[Path, dict[str, str]]:
    """Provision an identity if absent, then materialize its keystore in a job workspace."""
    bundle = None
    if vault.contains(app_id):
        try:
            bundle = json.loads(vault.retrieve(app_id))
        except (KeystoreVaultError, json.JSONDecodeError) as exc:
            raise SigningError("Existing signing identity is unreadable; refusing to replace it") from exc

    if not isinstance(bundle, dict) or "keystore_b64" not in bundle:
        store_password = _secret()
        key_password = _secret()
        alias = "app-signing"
        work_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="aaf-keygen-", dir=work_root) as temp_dir:
            key_path = Path(temp_dir) / "upload-key.jks"
            env = os.environ.copy()
            env["AAF_KEYTOOL_STOREPASS"] = store_password
            env["AAF_KEYTOOL_KEYPASS"] = key_password
            command = [
                keytool, "-genkeypair", "-v",
                "-keystore", str(key_path),
                "-storetype", "JKS",
                "-storepass:env", "AAF_KEYTOOL_STOREPASS",
                "-keypass:env", "AAF_KEYTOOL_KEYPASS",
                "-alias", alias,
                "-keyalg", "RSA",
                "-keysize", "3072",
                "-validity", "10000",
                "-dname", "CN=Android App Upload,O=App Factory,C=US",
            ]
            completed = subprocess.run(
                command, env=env, capture_output=True, text=True, timeout=90, check=False
            )
            if completed.returncode != 0 or not key_path.is_file():
                raise SigningError("keytool failed while creating the app signing identity")
            bundle = {
                "keystore_b64": base64.b64encode(key_path.read_bytes()).decode("ascii"),
                "store_password": store_password,
                "key_password": key_password,
                "key_alias": alias,
                "store_type": "JKS",
            }
        vault.store(app_id, json.dumps(bundle, separators=(",", ":")).encode("utf-8"))

    try:
        raw = base64.b64decode(bundle["keystore_b64"], validate=True)
        if not raw or not bundle["store_password"] or not bundle["key_password"]:
            raise ValueError("Incomplete signing bundle")
    except (KeyError, ValueError, TypeError) as exc:
        raise SigningError("Stored signing bundle is invalid") from exc

    job_key_dir = work_root / "signing"
    job_key_dir.mkdir(parents=True, exist_ok=True)
    key_path = job_key_dir / "upload-key.jks"
    key_path.write_bytes(raw)
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        # Windows NTFS ACLs must be configured for the dedicated worker identity.
        pass
    credentials = {
        "AAF_SIGNING_STORE_FILE": str(key_path),
        "AAF_SIGNING_STORE_PASSWORD": bundle["store_password"],
        "AAF_SIGNING_KEY_ALIAS": bundle["key_alias"],
        "AAF_SIGNING_KEY_PASSWORD": bundle["key_password"],
        "AAF_SIGNING_STORE_TYPE": bundle["store_type"],
    }
    return key_path, credentials


def _fingerprint(output: str) -> str | None:
    for line in output.splitlines():
        lowered = line.lower()
        if "sha-256 digest:" in lowered:
            value = line.split(":", 1)[-1]
        elif "sha256:" in lowered:
            value = line[lowered.index("sha256:") + len("sha256:") :]
        else:
            continue
        normalized = "".join(ch for ch in value if ch.lower() in "0123456789abcdef")
        if len(normalized) == 64:
            return normalized.lower()
    return None


def verify_release_signature(
    artifact: Path,
    build_type: str,
    keytool: str,
    apksigner: str,
    signing_env: dict[str, str],
) -> None:
    """Require a valid artifact signature matching this app's generated upload key."""
    key_command = [
        keytool, "-list", "-v",
        "-keystore", signing_env["AAF_SIGNING_STORE_FILE"],
        "-storepass:env", "AAF_SIGNING_STORE_PASSWORD",
        "-alias", signing_env["AAF_SIGNING_KEY_ALIAS"],
    ]
    key_result = subprocess.run(
        key_command, env={**os.environ, **signing_env}, capture_output=True,
        text=True, timeout=60, check=False
    )
    if key_result.returncode != 0:
        raise SigningError("Unable to inspect the generated app signing certificate")
    expected = _fingerprint(key_result.stdout + key_result.stderr)
    if not expected:
        raise SigningError("Could not read SHA-256 fingerprint from the app signing key")

    if build_type == "apk":
        command = [apksigner, "verify", "--verbose", "--print-certs", str(artifact)]
    elif build_type == "aab":
        command = [keytool, "-printcert", "-jarfile", str(artifact)]
    else:
        raise SigningError("Unsupported Android artifact type")
    result = subprocess.run(
        command, env={**os.environ, **signing_env}, capture_output=True,
        text=True, timeout=60, check=False
    )
    if result.returncode != 0:
        raise SigningError("Android release artifact signature verification failed")
    actual = _fingerprint(result.stdout + result.stderr)
    if not actual or actual != expected:
        raise SigningError("Release artifact was not signed with this app's registered upload key")


def remove_signing_material(work_root: Path) -> None:
    signing_dir = work_root / "signing"
    if signing_dir.exists():
        shutil.rmtree(signing_dir, ignore_errors=True)
