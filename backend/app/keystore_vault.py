"""Encrypted-at-rest storage for Android signing keystores.

The master key must be supplied out-of-band and kept separate from this data directory.
This module deliberately does not generate keys or invoke keytool.
"""
import base64
import binascii
import os
import tempfile
from pathlib import Path
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_MAGIC = b"AAF1"
_NONCE_BYTES = 12
_KEY_BYTES = 32


class KeystoreVaultError(RuntimeError):
    pass


class KeystoreVault:
    def __init__(self, root: str | Path, master_key_b64: str) -> None:
        try:
            key = base64.b64decode(master_key_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise KeystoreVaultError("Keystore master key must be valid base64") from exc
        if len(key) != _KEY_BYTES:
            raise KeystoreVaultError("Keystore master key must decode to exactly 32 bytes")
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._cipher = AESGCM(key)

    @staticmethod
    def _safe_app_id(app_id: str) -> str:
        try:
            return str(UUID(app_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise KeystoreVaultError("Invalid app identifier") from exc

    def _path_for(self, app_id: str) -> Path:
        safe_id = self._safe_app_id(app_id)
        path = (self.root / f"{safe_id}.jks.enc").resolve()
        if not path.is_relative_to(self.root):
            raise KeystoreVaultError("Invalid keystore path")
        return path

    def contains(self, app_id: str) -> bool:
        return self._path_for(app_id).is_file()

    def store(self, app_id: str, keystore_bytes: bytes) -> str:
        if not keystore_bytes:
            raise KeystoreVaultError("Keystore data cannot be empty")
        safe_id = self._safe_app_id(app_id)
        nonce = os.urandom(_NONCE_BYTES)
        ciphertext = self._cipher.encrypt(nonce, keystore_bytes, safe_id.encode("ascii"))
        envelope = _MAGIC + nonce + ciphertext
        destination = self._path_for(safe_id)
        temp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=self.root, prefix=".keystore-", suffix=".tmp", delete=False
            ) as handle:
                temp_name = handle.name
                handle.write(envelope)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.chmod(temp_name, 0o600)
            except OSError:
                # Windows ACLs must be enforced by the service account/deployment configuration.
                pass
            os.replace(temp_name, destination)
        finally:
            if temp_name and os.path.exists(temp_name):
                os.unlink(temp_name)
        return f"keystores/{safe_id}.jks.enc"

    def retrieve(self, app_id: str) -> bytes:
        safe_id = self._safe_app_id(app_id)
        path = self._path_for(safe_id)
        try:
            envelope = path.read_bytes()
        except FileNotFoundError as exc:
            raise KeystoreVaultError("Signing keystore was not found") from exc
        if len(envelope) < len(_MAGIC) + _NONCE_BYTES + 1 or not envelope.startswith(_MAGIC):
            raise KeystoreVaultError("Keystore envelope is invalid")
        nonce_start = len(_MAGIC)
        nonce = envelope[nonce_start : nonce_start + _NONCE_BYTES]
        ciphertext = envelope[nonce_start + _NONCE_BYTES :]
        try:
            return self._cipher.decrypt(nonce, ciphertext, safe_id.encode("ascii"))
        except Exception as exc:
            raise KeystoreVaultError("Keystore authentication failed; key or data may be invalid") from exc

    def delete(self, app_id: str) -> None:
        path = self._path_for(app_id)
        try:
            path.unlink()
        except FileNotFoundError:
            return
