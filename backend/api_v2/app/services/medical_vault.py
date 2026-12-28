"""MediNexus AI API v2 - Encrypted Medical Document Vault Utilities.

Provides authenticated encryption at rest using AES-256-GCM (HKDF-SHA256 derived key)
with backward-compatible decryption for legacy Fernet-encrypted vault assets,
strict magic-byte / MIME / size validation, and path-traversal-safe storage keys.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import logging
import os
from pathlib import Path
import re
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

log = logging.getLogger("medinexus.medical_vault")

_VAULT_MAGIC = b"MNX1"
_TEXT_PREFIX = "mnx1:"
_VAULT_AAD = b"medinexus-medical-vault-aes256gcm-v1"
_ALLOWED_TYPES: dict[str, tuple[str, str]] = {
    ".pdf": ("application/pdf", "PDF"),
    ".png": ("image/png", "PNG"),
    ".jpg": ("image/jpeg", "JPEG"),
    ".jpeg": ("image/jpeg", "JPEG"),
    ".tif": ("image/tiff", "TIFF"),
    ".tiff": ("image/tiff", "TIFF"),
    ".txt": ("text/plain", "TEXT"),
}
_STORAGE_KEY = re.compile(r"^[0-9a-f]{32}\.enc$")


def sanitize_filename(filename: str | None) -> str:
    """Strip directory segments and unsafe characters from an uploaded filename."""
    name = (filename or "medical-document").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._")
    if not name:
        name = "medical-document"
    return name[:255]


def safe_download_filename(filename: str | None, fallback: str = "medical-document.pdf") -> str:
    """Sanitize a filename for Content-Disposition headers preventing CRLF/quote injection."""
    cleaned = sanitize_filename(filename or fallback)
    return cleaned.replace('"', "").replace("\r", "").replace("\n", "") or fallback


def _is_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def validate_vault_document(filename: str | None, data: bytes) -> tuple[str, str]:
    """Validate uploaded vault document size, extension, and magic-byte signature."""
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    extension = Path(safe_name).suffix.casefold()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The uploaded document is empty",
        )
    if len(data) > settings.MEDICAL_DOCUMENT_MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="The document exceeds the upload size limit",
        )
    if extension not in _ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="This document type is not supported",
        )

    expected_mime, signature = _ALLOWED_TYPES[extension]
    if signature == "PDF":
        valid = b"%PDF-" in data[:1024]
    elif signature == "PNG":
        valid = data.startswith(b"\x89PNG\r\n\x1a\n")
    elif signature == "JPEG":
        valid = data.startswith(b"\xff\xd8\xff")
    elif signature == "TIFF":
        valid = data.startswith((b"II*\x00", b"MM\x00*"))
    else:
        valid = b"\x00" not in data and _is_utf8(data)

    if not valid:
        raise HTTPException(
            status_code=status.HTTP_415_UNPROCESSABLE_ENTITY
            if False
            else status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="The file content does not match its declared document type",
        )
    return safe_name, expected_mime


async def read_bounded_upload(upload: UploadFile) -> bytes:
    """Read UploadFile up to MEDICAL_DOCUMENT_MAX_BYTES + 1 and fail fast on oversize."""
    max_bytes = get_settings().MEDICAL_DOCUMENT_MAX_BYTES
    try:
        data = await upload.read(max_bytes + 1)
    finally:
        await upload.close()
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"The file size exceeds the allowed limit ({max_bytes // (1024 * 1024)} MB)",
        )
    return data


def derive_vault_hmac_signing_key() -> bytes:
    """Derive a domain-separated HMAC-SHA256 signing key from configured vault secret."""
    settings = get_settings()
    raw: bytes | None = None
    if settings.MEDICAL_DOCUMENT_ENCRYPTION_KEY:
        key_str = settings.MEDICAL_DOCUMENT_ENCRYPTION_KEY.strip()
        try:
            raw = base64.urlsafe_b64decode(key_str.encode("ascii"))
        except (ValueError, binascii.Error, UnicodeEncodeError):
            if len(key_str) == 64:
                try:
                    raw = bytes.fromhex(key_str)
                except ValueError:
                    raw = None
    if not raw:
        if (settings.ENVIRONMENT or "").strip().lower() == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Medical document signing key is not configured",
            )
        raw = settings.effective_jwt_secret.encode("utf-8")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"medinexus-report-seal-salt-v1",
        info=b"medinexus-hmac-sha256-seal-v1",
    ).derive(raw)


class EncryptedMedicalVault:
    """AES-256-GCM authenticated symmetric vault with legacy Fernet read support."""

    cipher_algorithm = "AES-256-GCM"

    def __init__(self) -> None:
        settings = get_settings()
        key = settings.MEDICAL_DOCUMENT_ENCRYPTION_KEY
        if not key:
            env_name = (settings.ENVIRONMENT or "").strip().lower()
            if env_name in {"test", "ci", "testing"}:
                derived = hashlib.sha256(settings.effective_jwt_secret.encode("utf-8")).digest()
                key = base64.urlsafe_b64encode(derived).decode("ascii")
            else:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Private medical document storage is not configured",
                )

        raw_key: bytes | None = None
        fernet_instance: Fernet | None = None
        try:
            key_ascii = key.strip()
            try:
                fernet_instance = Fernet(key_ascii.encode("ascii"))
                raw_key = base64.urlsafe_b64decode(key_ascii.encode("ascii"))
            except (ValueError, binascii.Error, UnicodeEncodeError):
                if len(key_ascii) == 64:
                    raw_key = bytes.fromhex(key_ascii)
        except ValueError:
            raw_key = None

        if not raw_key or len(raw_key) < 32:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Private medical document storage encryption key is invalid",
            )

        aes_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b"medinexus-vault-salt-v1",
            info=b"medinexus-aes-256-gcm-v1",
        ).derive(raw_key)

        self._aesgcm = AESGCM(aes_key)
        self._fernet = fernet_instance
        self._root = Path(settings.MEDICAL_DOCUMENT_STORAGE_PATH).expanduser().resolve()

    def _encrypt_bytes(self, plaintext: bytes) -> bytes:
        nonce = os.urandom(12)
        ciphertext = self._aesgcm.encrypt(nonce, plaintext, _VAULT_AAD)
        return _VAULT_MAGIC + nonce + ciphertext

    def _decrypt_bytes(self, encrypted: bytes) -> bytes:
        if encrypted.startswith(_VAULT_MAGIC):
            if len(encrypted) < len(_VAULT_MAGIC) + 12 + 16:
                raise InvalidToken("Malformed AES-256-GCM vault payload")
            nonce = encrypted[len(_VAULT_MAGIC) : len(_VAULT_MAGIC) + 12]
            ciphertext = encrypted[len(_VAULT_MAGIC) + 12 :]
            return self._aesgcm.decrypt(nonce, ciphertext, _VAULT_AAD)
        if self._fernet is not None:
            return self._fernet.decrypt(encrypted)
        raise InvalidToken("Unsupported vault ciphertext envelope")

    def resolve_path(self, storage_key: str) -> Path:
        """Validate strict UUID storage key format to eliminate path traversal."""
        if not _STORAGE_KEY.fullmatch(storage_key):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="The original document is unavailable",
            )
        return self._root / storage_key

    def store(self, plaintext: bytes) -> tuple[str, str]:
        """Encrypt and atomically persist bytes to vault root, returning (storage_key, sha256)."""
        storage_key = f"{uuid.uuid4().hex}.enc"
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(self._root, 0o700)
        destination = self.resolve_path(storage_key)
        temporary = self._root / f".{uuid.uuid4().hex}.tmp"
        try:
            with temporary.open("xb") as stream:
                stream.write(self._encrypt_bytes(plaintext))
            if os.name != "nt":
                os.chmod(temporary, 0o600)
            os.replace(temporary, destination)
        except OSError:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                log.warning("Could not remove temporary encrypted medical document")
            log.warning("Private medical document storage write failed")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The document could not be stored securely",
            ) from None
        return storage_key, hashlib.sha256(plaintext).hexdigest()

    def retrieve(
        self, storage_key: str | None, expected_checksum: str | None = None
    ) -> bytes:
        """Decrypt and verify integrity of a stored vault asset."""
        if not storage_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="The original document is unavailable",
            )
        try:
            encrypted = self.resolve_path(storage_key).read_bytes()
            plaintext = self._decrypt_bytes(encrypted)
            if expected_checksum and not hmac.compare_digest(
                hashlib.sha256(plaintext).hexdigest(), expected_checksum.lower()
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Cryptographic document integrity check failed",
                )
            return plaintext
        except FileNotFoundError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Stored medical document file not found",
            ) from None
        except (InvalidTag, InvalidToken, OSError):
            log.warning("Private medical document read failed")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The document could not be retrieved securely",
            ) from None

    def delete(self, storage_key: str) -> None:
        """Clean up vault file if DB persistence fails."""
        try:
            self.resolve_path(storage_key).unlink(missing_ok=True)
        except OSError:
            log.warning("Private medical document cleanup failed")

    def encrypt_text(self, plaintext: str | None) -> str | None:
        """Encrypt sensitive clinical text (notes/impressions) with AES-256-GCM (mnx1: envelope)."""
        if plaintext is None:
            return None
        stripped = plaintext.strip()
        if not stripped:
            return stripped
        if stripped.startswith(_TEXT_PREFIX):
            return stripped
        token = base64.urlsafe_b64encode(self._encrypt_bytes(stripped.encode("utf-8"))).decode("ascii")
        return f"{_TEXT_PREFIX}{token}"

    def decrypt_text(self, stored: str | None) -> str | None:
        """Decrypt AES-256-GCM encrypted clinical text, tolerating legacy plaintext entries."""
        if stored is None:
            return None
        if not stored.startswith(_TEXT_PREFIX):
            return stored
        encoded = stored[len(_TEXT_PREFIX) :]
        try:
            raw = base64.urlsafe_b64decode(encoded.encode("ascii"))
            return self._decrypt_bytes(raw).decode("utf-8")
        except (ValueError, binascii.Error, InvalidTag, InvalidToken, UnicodeDecodeError):
            log.warning("Clinical text decryption failed")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Protected clinical notes could not be decrypted securely",
            ) from None
