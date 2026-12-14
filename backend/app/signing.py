"""Create and load one encrypted Android signing identity per app."""
import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from app.keystore_vault import KeystoreVault, KeystoreVaultError


class SigningError(RuntimeError):
    pass


def _secret() -> str:
    return secrets.token_urlsafe(32)


def _escape_dn(value: str) -> str:
    """Escape values for keytool's distinguished-name parser."""
    return re.sub(r'([,+"\\<>;=])', r'\\\1', value.strip())


def _certificate_metadata(output: str, subject: dict[str, str], alias: str) -> dict:
    fingerprint = None
    serial_number = None
    for line in output.splitlines():
        lowered = line.strip().lower()
        if lowered.startswith("sha256:") or lowered.startswith("sha-256 digest:"):
            normalized = "".join(ch for ch in line.split(":", 1)[1] if ch.lower() in "0123456789abcdef")
            if len(normalized) == 64:
                fingerprint = normalized.lower()
        if lowered.startswith("serial number:"):
            serial_number = line.split(":", 1)[1].strip().replace(":", "").lower()
    return {
        "subject": subject, "alias": alias, "key_algorithm": "RSA", "key_size": 3072,
        "certificate_type": "X.509", "certificate_fingerprint_sha256": fingerprint,
        "certificate_serial_number": serial_number, "certificate_validity_days": 10000,
    }


def ensure_signing_identity(
    app_id: str, vault: KeystoreVault, keytool: str, work_root: Path,
    certificate_subject: dict[str, str] | None = None,
) -> tuple[Path, dict[str, str]]:
    """Provision an identity if absent; never silently replace an existing identity."""
    bundle = None
    if vault.contains(app_id):
        try:
            bundle = json.loads(vault.retrieve(app_id))
        except (KeystoreVaultError, json.JSONDecodeError) as exc:
            raise SigningError("Existing signing identity is unreadable; refusing to replace it") from exc

    if bundle is None:
        subject = certificate_subject or {
            "common_name": "Android App Upload", "organization": "App Factory",
            "organizational_unit": "Development", "city": "Unknown", "state": "Unknown", "country": "US",
        }
        required = ("common_name", "organization", "organizational_unit", "city", "state", "country")
        if any(not str(subject.get(key, "")).strip() for key in required):
            raise SigningError("All certificate subject fields are required for a new signing identity")
        store_password, key_password = _secret(), _secret()
        alias = f"app-upload-{app_id.replace('-', '')[:12]}"
        work_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="aaf-keygen-", dir=work_root) as temp_dir:
            key_path = Path(temp_dir) / "upload-key.jks"
            env = os.environ.copy()
            env["AAF_KEYTOOL_STOREPASS"] = store_password
            env["AAF_KEYTOOL_KEYPASS"] = key_password
            dn = ",".join([
                f"CN={_escape_dn(subject['common_name'])}", f"OU={_escape_dn(subject['organizational_unit'])}",
                f"O={_escape_dn(subject['organization'])}", f"L={_escape_dn(subject['city'])}",
                f"ST={_escape_dn(subject['state'])}", f"C={_escape_dn(subject['country'].upper())}",
            ])
            command = [
                keytool, "-genkeypair", "-v", "-keystore", str(key_path), "-storetype", "JKS",
                "-storepass:env", "AAF_KEYTOOL_STOREPASS", "-keypass:env", "AAF_KEYTOOL_KEYPASS",
                "-alias", alias, "-keyalg", "RSA", "-keysize", "3072", "-validity", "10000", "-dname", dn,
            ]
            completed = subprocess.run(command, env=env, capture_output=True, text=True, timeout=90, check=False)
            if completed.returncode != 0 or not key_path.is_file():
                raise SigningError("keytool failed while creating the app signing identity")
            inspect = subprocess.run(
                [keytool, "-list", "-v", "-keystore", str(key_path),
                 "-storepass:env", "AAF_KEYTOOL_STOREPASS", "-alias", alias],
                env=env, capture_output=True, text=True, timeout=60, check=False,
            )
            if inspect.returncode != 0:
                raise SigningError("Unable to inspect the newly generated signing certificate")
            metadata = _certificate_metadata(inspect.stdout + inspect.stderr, subject, alias)
            if not metadata["certificate_fingerprint_sha256"]:
                raise SigningError("Could not read SHA-256 fingerprint from the generated certificate")
            bundle = {
                "keystore_b64": base64.b64encode(key_path.read_bytes()).decode("ascii"),
                "store_password": store_password, "key_password": key_password,
                "key_alias": alias, "store_type": "JKS", "certificate_metadata": metadata,
                "created_at_utc": datetime.now(timezone.utc).isoformat(),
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
        pass
    credentials = {
        "AAF_SIGNING_STORE_FILE": str(key_path), "AAF_SIGNING_STORE_PASSWORD": bundle["store_password"],
        "AAF_SIGNING_KEY_ALIAS": bundle["key_alias"], "AAF_SIGNING_KEY_PASSWORD": bundle["key_password"],
        "AAF_SIGNING_STORE_TYPE": bundle["store_type"],
    }
    return key_path, credentials


def _fingerprint(output: str) -> str | None:
    for line in output.splitlines():
        lowered = line.lower()
        if "sha-256 digest:" in lowered:
            value = line.split(":", 1)[-1]
        elif "sha256:" in lowered:
            value = line[lowered.index("sha256:") + len("sha256:"):]
        else:
            continue
        normalized = "".join(ch for ch in value if ch.lower() in "0123456789abcdef")
        if len(normalized) == 64:
            return normalized.lower()
    return None


def verify_release_signature(
    artifact: Path, build_type: str, keytool: str, apksigner: str, signing_env: dict[str, str],
) -> None:
    """Require a valid artifact signature matching this app's registered upload key."""
    key_command = [
        keytool, "-list", "-v", "-keystore", signing_env["AAF_SIGNING_STORE_FILE"],
        "-storepass:env", "AAF_SIGNING_STORE_PASSWORD", "-alias", signing_env["AAF_SIGNING_KEY_ALIAS"],
    ]
    key_result = subprocess.run(
        key_command, env={**os.environ, **signing_env}, capture_output=True, text=True, timeout=60, check=False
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
        command, env={**os.environ, **signing_env}, capture_output=True, text=True, timeout=60, check=False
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
