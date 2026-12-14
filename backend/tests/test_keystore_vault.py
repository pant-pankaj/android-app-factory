import base64
import os
from uuid import uuid4

import pytest

from app.keystore_vault import KeystoreVault, KeystoreVaultError


def test_keystore_round_trip(tmp_path) -> None:
    app_id = str(uuid4())
    key = base64.b64encode(os.urandom(32)).decode("ascii")
    vault = KeystoreVault(tmp_path, key)
    secret = b"test keystore bytes - never plaintext on disk"

    reference = vault.store(app_id, secret)
    encrypted_file = tmp_path / f"{app_id}.jks.enc"

    assert reference == f"keystores/{app_id}.jks.enc"
    assert encrypted_file.read_bytes() != secret
    assert vault.retrieve(app_id) == secret


def test_keystore_authentication_rejects_wrong_master_key(tmp_path) -> None:
    app_id = str(uuid4())
    first_key = base64.b64encode(os.urandom(32)).decode("ascii")
    second_key = base64.b64encode(os.urandom(32)).decode("ascii")
    KeystoreVault(tmp_path, first_key).store(app_id, b"private signing material")

    with pytest.raises(KeystoreVaultError, match="authentication failed"):
        KeystoreVault(tmp_path, second_key).retrieve(app_id)


def test_invalid_master_key_is_rejected(tmp_path) -> None:
    with pytest.raises(KeystoreVaultError):
        KeystoreVault(tmp_path, "not-base64")


def test_invalid_app_id_is_rejected(tmp_path) -> None:
    key = base64.b64encode(os.urandom(32)).decode("ascii")
    vault = KeystoreVault(tmp_path, key)
    with pytest.raises(KeystoreVaultError):
        vault.store("../outside", b"secret")
