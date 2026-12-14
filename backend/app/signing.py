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


def remove_signing_material(work_root: Path) -> None:
    signing_dir = work_root / "signing"
    if signing_dir.exists():
        shutil.rmtree(signing_dir, ignore_errors=True)
