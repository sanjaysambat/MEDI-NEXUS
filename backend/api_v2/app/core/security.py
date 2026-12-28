"""MediNexus AI API v2 - Security & Cryptographic Utilities.

Handles Argon2id password hashing, password complexity validation,
and PyJWT token generation and verification.
Zero passwords or secrets are ever hardcoded or exposed in logs.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets
from typing import Any
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
import jwt

from app.core.config import get_settings

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash("dummy-not-a-real-password-for-timing-equalization")


def validate_password_strength(password: str) -> str:
    """Validate that password meets security complexity requirements.

    Requirements:
    - Minimum 8 characters, maximum 128 characters
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one numerical digit
    - At least one special character
    """
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if len(password) > 128:
        raise ValueError("Password cannot exceed 128 characters")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must contain at least one uppercase letter")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must contain at least one lowercase letter")
    if not re.search(r"[0-9]", password):
        raise ValueError("Password must contain at least one number")
    if not re.search(r'[!@#$%^&*(),.?":{}|<>\-_=+\\\[\]/`~;]', password):
        raise ValueError("Password must contain at least one special character")
    return password


def hash_password(password: str) -> str:
    """Hash plaintext password using Argon2id."""
    return _hasher.hash(password)


def verify_password(hashed_password: str, password: str) -> bool:
    """Verify password against Argon2id hash."""
    try:
        return _hasher.verify(hashed_password, password)
    except (VerificationError, InvalidHashError):
        return False


def verify_dummy(password: str) -> bool:
    """Equalize timing for unknown users to protect against timing attacks."""
    return verify_password(_DUMMY_HASH, password)


def hash_jti(jti: str) -> str:
    """Compute SHA-256 hex digest for JWT identifier (JTI) storage."""
    return hashlib.sha256(jti.encode("utf-8")).hexdigest()


def create_access_token(user_id: uuid.UUID | str, extra_claims: dict[str, Any] | None = None) -> str:
    """Create a short-lived access JWT containing only minimal required claims.

    PHI, diagnoses, prescriptions, and passwords MUST NEVER be included.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    jti = secrets.token_hex(16)

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": "access",
        "jti": jti,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_MINUTES),
    }

    if extra_claims:
        # Sanitize any attempted injection of sensitive fields
        sanitized = {
            k: v
            for k, v in extra_claims.items()
            if k not in {"password", "hashed_password", "medical", "phi", "diagnosis", "rx"}
        }
        payload.update(sanitized)

    return jwt.encode(payload, settings.effective_jwt_secret, algorithm=settings.ALGORITHM)


def create_refresh_token(user_id: uuid.UUID | str) -> tuple[str, str]:
    """Create a long-lived refresh JWT and return (token, raw_jti)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    jti = secrets.token_hex(16)

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": "refresh",
        "jti": jti,
        "iat": now,
        "exp": now + timedelta(days=settings.REFRESH_TOKEN_DAYS),
    }

    token = jwt.encode(payload, settings.effective_jwt_refresh_secret, algorithm=settings.ALGORITHM)
    return token, jti


def create_signaling_token(
    user_id: uuid.UUID | str,
    session_id: uuid.UUID | str,
    role: str,
    expires_seconds: int = 180,
) -> str:
    """Create a short-lived single-purpose JWT for WebRTC signaling authentication.

    Valid for only 180 seconds to establish the WebSocket handshake.
    Contains zero PHI and cannot be used for REST API access.
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    jti = secrets.token_hex(16)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "session_id": str(session_id),
        "role": role,
        "type": "signaling",
        "jti": jti,
        "iat": now,
        "exp": now + timedelta(seconds=expires_seconds),
    }
    return jwt.encode(payload, settings.effective_jwt_secret, algorithm=settings.ALGORITHM)


def decode_token(token: str, expected_type: str | None = "access") -> dict[str, Any]:
    """Decode and validate a JWT, ensuring matching expected type if specified."""
    settings = get_settings()
    secret = (
        settings.effective_jwt_refresh_secret
        if expected_type == "refresh"
        else settings.effective_jwt_secret
    )

    try:
        payload = jwt.decode(token, secret, algorithms=[settings.ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise jwt.InvalidTokenError("Token has expired") from None
    except jwt.PyJWTError as exc:
        raise jwt.InvalidTokenError(f"Invalid token: {exc}") from exc

    if expected_type is not None and payload.get("type") != expected_type:
        raise jwt.InvalidTokenError(f"Expected '{expected_type}' token type, got '{payload.get('type')}'")

    return payload


def create_prescription_token(prescription_id: uuid.UUID | str, expires_at: datetime | None = None) -> str:
    """Create a tamper-proof signed JWT verification token for a prescription."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if expires_at:
        exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
    else:
        exp = now + timedelta(days=30)
    payload: dict[str, Any] = {
        "sub": str(prescription_id),
        "type": "prescription_verify",
        "iat": now,
        "exp": exp,
    }
    return jwt.encode(payload, settings.effective_jwt_secret, algorithm=settings.ALGORITHM)


def decode_prescription_token(token: str) -> dict[str, Any]:
    """Decode and verify a signed prescription verification token."""
    settings = get_settings()
    data = jwt.decode(token, settings.effective_jwt_secret, algorithms=[settings.ALGORITHM])
    if data.get("type") != "prescription_verify":
        raise jwt.InvalidTokenError("Invalid token type for prescription verification")
    return data


def create_consent_token(
    consent_id: uuid.UUID | str,
    patient_id: uuid.UUID | str,
    recipient_doctor_id: uuid.UUID | str | None,
    scope: str,
    expires_at: datetime | None = None,
) -> str:
    """Create a tamper-proof signed JWT verification token for a patient consent grant."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if expires_at:
        exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
    else:
        exp = now + timedelta(days=30)
    payload: dict[str, Any] = {
        "sub": str(consent_id),
        "type": "consent_access",
        "patient_id": str(patient_id),
        "recipient_id": str(recipient_doctor_id) if recipient_doctor_id else None,
        "scope": scope,
        "iat": now,
        "exp": exp,
    }
    return jwt.encode(payload, settings.effective_jwt_secret, algorithm=settings.ALGORITHM)


def decode_consent_token(token: str) -> dict[str, Any]:
    """Decode and verify a signed consent verification token."""
    settings = get_settings()
    data = jwt.decode(token, settings.effective_jwt_secret, algorithms=[settings.ALGORITHM])
    if data.get("type") != "consent_access":
        raise jwt.InvalidTokenError("Invalid token type for consent verification")
    return data


