"""
Single adapter between Step 10 and the EXISTING MediNexus code.
Nothing here creates a second auth / audit / notification / timeline system:
it imports what exists and falls back to safe no-ops/denials.

ADAPT THE IMPORT PATHS + CONSTANTS BELOW to your repo (inspect first).
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

log = logging.getLogger("medinexus.pharmacy")

# ---- table names of existing models (used for foreign keys) -------------
USERS_TABLE = "users"
HOSPITALS_TABLE = "hospitals"
MEDICAL_RECORDS_TABLE = "medical_records"
DOCUMENTS_TABLE = "documents"          # Step 6 secure vault
API_PREFIX = "/api"

# ---- reuse existing Base / session / auth ---------------------------------
try:
    from app.db.base_class import Base  # type: ignore
except Exception:  # pragma: no cover
    try:
        from app.db.base import Base  # type: ignore
    except Exception:
        from sqlalchemy.orm import DeclarativeBase

        class Base(DeclarativeBase):  # standalone fallback (tests)
            pass

try:
    from app.db.session import get_db  # type: ignore
except Exception:  # pragma: no cover
    def get_db():
        raise RuntimeError("Wire get_db in integration.py")

try:
    from app.api.deps import get_current_user  # type: ignore
except Exception:  # pragma: no cover
    def get_current_user():
        raise RuntimeError("Wire get_current_user in integration.py")


def role_of(user: Any) -> str:
    r = getattr(user, "role", None)
    r = getattr(r, "value", r)
    return str(r or "").lower()


# ---- hooks into existing subsystems --------------------------------------
_hooks: dict[str, Optional[Callable]] = {
    "audit": None,                 # (db, user, action, resource_type, resource_id, meta)
    "notify": None,                # (db, user_id, event, payload)
    "timeline": None,              # (db, patient_id, event_type, ref_type, ref_id, title)
    "doctor_can_prescribe": None,  # (db, doctor_user, patient_id) -> bool
    "resolve_patient_id": None,    # (db, user) -> patient id (default: user.id)
}


def configure(**kwargs: Callable) -> None:
    for k, v in kwargs.items():
        if k not in _hooks:
            raise KeyError(k)
        _hooks[k] = v


def audit(db, user, action, resource_type: str, resource_id=None, **meta) -> None:
    fn = _hooks["audit"]
    action = getattr(action, "value", action)
    if fn:
        fn(db, user, action, resource_type, resource_id, meta)
    else:
        log.info("AUDIT %s %s#%s by=%s", action, resource_type, resource_id, getattr(user, "id", None))


def notify(db, user_id, event, payload: dict | None = None) -> None:
    """Payloads must NOT contain medication details (insecure channels)."""
    fn = _hooks["notify"]
    event = getattr(event, "value", event)
    if fn:
        fn(db, user_id, event, payload or {})
    else:
        log.info("NOTIFY %s -> user %s", event, user_id)


def timeline(db, patient_id, event_type: str, ref_type: str, ref_id, title: str) -> None:
    """Writes into the Step 6 Medical Timeline (no second timeline)."""
    fn = _hooks["timeline"]
    if fn:
        fn(db, patient_id, event_type, ref_type, ref_id, title)
    else:
        log.info("TIMELINE %s patient=%s %s#%s", event_type, patient_id, ref_type, ref_id)


def doctor_can_prescribe(db, doctor, patient_id) -> bool:
    fn = _hooks["doctor_can_prescribe"]
    if fn:
        return bool(fn(db, doctor, patient_id))
    log.warning("doctor_can_prescribe hook not configured -> denying")
    return False  # secure by default


def resolve_patient_id(db, user):
    fn = _hooks["resolve_patient_id"]
    return fn(db, user) if fn else user.id
