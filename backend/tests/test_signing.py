import base64
import json
import os
import shutil
from pathlib import Path
from uuid import uuid4

import pytest

from app.keystore_vault import KeystoreVault
from app.signing import SigningError, _fingerprint, ensure_signing_identity


def test_signing_identity_is_created_once_and_reused(tmp_path: Path) -> None:
    keytool = shutil.which("keytool")
    if not keytool:
        pytest.skip("JDK keytool is not installed in this test environment")
    master = base64.b64encode(os.urandom(32)).decode("ascii")
    vault = KeystoreVault(tmp_path / "vault", master)
    app_id = str(uuid4())
    subject = {
        "common_name": "QA Owner",
        "organization": "QA Company",
        "organizational_unit": "Android",
        "city": "New York",
        "state": "New York",
        "country": "US",
    }

    key_path, env = ensure_signing_identity(
        app_id, vault, keytool, tmp_path / "jobs", certificate_subject=subject
    )
    original = json.loads(vault.retrieve(app_id))
    assert key_path.is_file()
    assert env["AAF_SIGNING_STORE_PASSWORD"]
    assert env["AAF_SIGNING_KEY_PASSWORD"]
    assert original["key_alias"] == f"app-upload-{app_id.replace('-', '')[:12]}"
    assert original["certificate_metadata"]["subject"] == subject
    assert len(original["certificate_metadata"]["certificate_fingerprint_sha256"]) == 64
    assert original["certificate_metadata"]["key_algorithm"] == "RSA"
    assert original["certificate_metadata"]["key_size"] == 3072
    assert original["certificate_metadata"]["certificate_type"] == "X.509"

    key_path_2, env_2 = ensure_signing_identity(
        app_id, vault, keytool, tmp_path / "jobs-2",
        certificate_subject={**subject, "common_name": "Must Not Replace"},
    )
    reused = json.loads(vault.retrieve(app_id))
    assert key_path_2.is_file()
    assert reused == original
    assert env_2["AAF_SIGNING_STORE_PASSWORD"] == env["AAF_SIGNING_STORE_PASSWORD"]


def test_corrupt_existing_signing_identity_is_not_replaced(tmp_path: Path) -> None:
    master = base64.b64encode(os.urandom(32)).decode("ascii")
    vault = KeystoreVault(tmp_path / "vault", master)
    app_id = str(uuid4())
    vault.store(app_id, b"not a valid signing bundle")

    with pytest.raises(SigningError, match="refusing to replace"):
        ensure_signing_identity(
            app_id, vault, "keytool", tmp_path / "jobs",
            certificate_subject={
                "common_name": "QA Owner", "organization": "QA Company",
                "organizational_unit": "Android", "city": "New York",
                "state": "New York", "country": "US",
            },
        )
    assert vault.retrieve(app_id) == b"not a valid signing bundle"


def test_fingerprint_parser_handles_keytool_and_apksigner_output() -> None:
    digest = "0123456789abcdef" * 4
    keytool = "SHA256: " + ":".join(
        digest[index:index + 2] for index in range(0, 64, 2)
    )
    apksigner = f"Signer #1 certificate SHA-256 digest: {digest}"
    assert _fingerprint(keytool) == digest
    assert _fingerprint(apksigner) == digest
