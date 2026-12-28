import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from app.core.config import get_settings

_ph = PasswordHasher()


def hash_password(p: str) -> str:
    return _ph.hash(p)


def verify_password(hashed: str, p: str) -> bool:
    try:
        return _ph.verify(hashed, p)
    except VerificationError:
        return False


def _encode(sub: str, kind: str, minutes: int, secret: str) -> tuple[str, str]:
    jti, now = secrets.token_hex(16), datetime.now(UTC)
    payload = {"sub": sub, "type": kind, "jti": jti, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, secret, algorithm="HS256"), jti


def create_access_token(user_id: uuid.UUID) -> str:
    s = get_settings()
    return _encode(str(user_id), "access", s.access_token_minutes, s.jwt_secret)[0]


def create_refresh_token(user_id: uuid.UUID) -> tuple[str, str]:
    s = get_settings()
    return _encode(str(user_id), "refresh", s.refresh_token_days * 24 * 60, s.jwt_refresh_secret)


def decode_token(token: str, kind: str) -> dict:
    s = get_settings()
    data = jwt.decode(token, s.jwt_secret if kind == "access" else s.jwt_refresh_secret, algorithms=["HS256"])
    if data.get("type") != kind:
        raise jwt.InvalidTokenError("wrong token type")
    return data


def hash_jti(jti: str) -> str:
    return hashlib.sha256(jti.encode()).hexdigest()


def create_prescription_token(prescription_id: uuid.UUID, expires_at: datetime | None = None) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    if expires_at:
        exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=UTC)
    else:
        exp = now + timedelta(days=30)
    payload = {
        "sub": str(prescription_id),
        "type": "prescription_verify",
        "iat": now,
        "exp": exp,
    }
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_prescription_token(token: str) -> dict:
    s = get_settings()
    data = jwt.decode(token, s.jwt_secret, algorithms=["HS256"])
    if data.get("type") != "prescription_verify":
        raise jwt.InvalidTokenError("wrong token type")
    return data


def create_consent_token(
    consent_id: uuid.UUID,
    patient_id: uuid.UUID,
    recipient_id: uuid.UUID,
    scope: str,
    expires_at: datetime | None = None,
) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    if expires_at:
        exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=UTC)
    else:
        exp = now + timedelta(days=30)
    payload = {
        "sub": str(consent_id),
        "patient_id": str(patient_id),
        "recipient_id": str(recipient_id),
        "scope": scope,
        "type": "consent_access",
        "iat": now,
        "exp": exp,
    }
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_consent_token(token: str) -> dict:
    s = get_settings()
    data = jwt.decode(token, s.jwt_secret, algorithms=["HS256"])
    if data.get("type") != "consent_access":
        raise jwt.InvalidTokenError("wrong token type")
    return data
