import base64
import binascii
import hashlib
import hmac
import logging
import os
import re
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import get_settings
from app.core.exceptions import AppError

log = logging.getLogger("medinexus.medical_vault")
_VAULT_MAGIC = b"MNX1"
_TEXT_PREFIX = "mnx1:"
_VAULT_AAD = b"medinexus-medical-vault-aes256gcm-v1"
_ALLOWED_TYPES = {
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
    name = (filename or "medical-document").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._")
    if not name:
        name = "medical-document"
    return name[:255]


def validate_document(filename: str | None, data: bytes) -> tuple[str, str]:
    safe_name = sanitize_filename(filename)
    extension = Path(safe_name).suffix.casefold()
    if not data:
        raise AppError("EMPTY_DOCUMENT", "The uploaded document is empty", 422)
    if len(data) > get_settings().medical_document_max_bytes:
        raise AppError("DOCUMENT_TOO_LARGE", "The document exceeds the upload size limit", 413)
    if extension not in _ALLOWED_TYPES:
        raise AppError("UNSUPPORTED_DOCUMENT_TYPE", "This document type is not supported", 415)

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
        raise AppError("INVALID_DOCUMENT_CONTENT", "The file content does not match its type", 415)
    return safe_name, expected_mime


def _is_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


class EncryptedMedicalVault:
    cipher_algorithm = "AES-256-GCM"

    def __init__(self) -> None:
        key = get_settings().medical_document_encryption_key
        if not key:
            raise AppError(
                "MEDICAL_VAULT_NOT_CONFIGURED",
                "Private medical document storage is not configured",
                503,
            )

        raw_key: bytes | None = None
        fernet_instance: Fernet | None = None
        try:
            key_ascii = key.strip()
            # Accept standard 44-char base64url Fernet-compatible 256-bit keys
            try:
                fernet_instance = Fernet(key_ascii.encode("ascii"))
                raw_key = base64.urlsafe_b64decode(key_ascii.encode("ascii"))
            except (ValueError, binascii.Error, UnicodeEncodeError):
                # Accept 64-char hex 256-bit keys
                if len(key_ascii) == 64:
                    raw_key = bytes.fromhex(key_ascii)
        except ValueError:
            raw_key = None

        if not raw_key or len(raw_key) < 32:
            raise AppError(
                "MEDICAL_VAULT_CONFIGURATION_INVALID",
                "Private medical document storage is not configured correctly",
                503,
            )

        # Derive domain-separated 256-bit key for AES-256-GCM authenticated encryption
        aes_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b"medinexus-vault-salt-v1",
            info=b"medinexus-aes-256-gcm-v1",
        ).derive(raw_key)

        self._aesgcm = AESGCM(aes_key)
        self._fernet = fernet_instance
        self._root = Path(get_settings().medical_document_storage_path).expanduser().resolve()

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

    def store(self, plaintext: bytes) -> tuple[str, str]:
        storage_key = f"{uuid.uuid4().hex}.enc"
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(self._root, 0o700)
        destination = self._path(storage_key)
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
            raise AppError(
                "MEDICAL_VAULT_UNAVAILABLE",
                "The document could not be stored securely",
                503,
            ) from None
        return storage_key, hashlib.sha256(plaintext).hexdigest()

    def retrieve(
        self, storage_key: str | None, expected_checksum: str | None = None
    ) -> bytes:
        if not storage_key:
            raise AppError("DOCUMENT_FILE_MISSING", "The original document is unavailable", 404)
        try:
            encrypted = self._path(storage_key).read_bytes()
            plaintext = self._decrypt_bytes(encrypted)
            if expected_checksum and not hmac.compare_digest(
                hashlib.sha256(plaintext).hexdigest(), expected_checksum
            ):
                raise AppError(
                    "DOCUMENT_INTEGRITY_FAILED",
                    "The document failed an integrity check",
                    422,
                )
            return plaintext
        except FileNotFoundError:
            raise AppError("DOCUMENT_FILE_MISSING", "The original document is unavailable", 404) from None
        except (InvalidTag, InvalidToken, OSError):
            log.warning("Private medical document read failed")
            raise AppError(
                "MEDICAL_VAULT_UNAVAILABLE",
                "The document could not be retrieved securely",
                503,
            ) from None

    def delete(self, storage_key: str) -> None:
        try:
            self._path(storage_key).unlink(missing_ok=True)
        except OSError:
            log.warning("Private medical document cleanup failed")

    def encrypt_text(self, plaintext: str) -> str:
        token = base64.urlsafe_b64encode(self._encrypt_bytes(plaintext.encode("utf-8"))).decode("ascii")
        return f"{_TEXT_PREFIX}{token}"

    def decrypt_text(self, ciphertext: str) -> str:
        try:
            if ciphertext.startswith(_TEXT_PREFIX):
                raw = base64.urlsafe_b64decode(ciphertext[len(_TEXT_PREFIX) :].encode("ascii"))
                return self._decrypt_bytes(raw).decode("utf-8")
            if self._fernet is not None:
                return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
            raise InvalidToken("Unsupported encrypted metadata format")
        except (InvalidTag, InvalidToken, ValueError, binascii.Error, UnicodeDecodeError, UnicodeEncodeError):
            log.warning("Encrypted medical metadata could not be decrypted")
            raise AppError(
                "MEDICAL_VAULT_UNAVAILABLE",
                "The document data could not be retrieved securely",
                503,
            ) from None

    def _path(self, storage_key: str) -> Path:
        if not _STORAGE_KEY.fullmatch(storage_key):
            raise AppError("DOCUMENT_FILE_MISSING", "The original document is unavailable", 404)
        return self._root / storage_key
