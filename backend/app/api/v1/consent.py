import uuid

from fastapi import APIRouter, Query

from app.core.dependencies import DB, CurrentUser
from app.schemas.clinical import ConsentIn, ConsentOut, ConsentVerifyTokenIn
from app.schemas.common import ok
from app.services.clinical import ConsentService

router = APIRouter(prefix="/consent", tags=["Patient Consent"])


@router.post("", status_code=201, response_model=dict, summary="Grant digital medical record consent (Patient only)")
async def grant_consent(
    data: ConsentIn,
    db: DB,
    user: CurrentUser,
):
    """
    Allows an authenticated patient to grant scope-limited, time-bound access
    to an authorized recipient doctor.
    """
    consent = await ConsentService(db).grant_consent(user, data)
    return ok(ConsentOut.model_validate(consent), "Digital access consent granted successfully")


@router.get("", response_model=dict, summary="List digital consents (Patient/Doctor/Admin scoped)")
async def list_consents(
    db: DB,
    user: CurrentUser,
    patient_id: uuid.UUID | None = Query(None, description="Optional patient ID filter (Admins)"),
):
    """
    - Patients receive consents they granted.
    - Doctors receive consents granted to them.
    - Administrators may filter by patient_id.
    """
    consents = await ConsentService(db).list_consents(user, patient_id=patient_id)
    return ok([ConsentOut.model_validate(c) for c in consents])


@router.post("/verify-token", response_model=dict, summary="Verify a time-bound consent access token")
async def verify_consent_token(
    data: ConsentVerifyTokenIn,
    db: DB,
    user: CurrentUser,
):
    """
    Verifies a signed consent access token, ensuring the consent is active,
    non-revoked, non-expired, and bound to the authenticated recipient doctor.
    """
    consent = await ConsentService(db).verify_consent_token(user, data.token)
    return ok(ConsentOut.model_validate(consent), "Consent token verified successfully")


@router.get("/{consent_id}", response_model=dict, summary="Get digital consent details")
async def get_consent(
    consent_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    consent = await ConsentService(db).get_consent(user, consent_id)
    return ok(ConsentOut.model_validate(consent))


@router.post("/{consent_id}/revoke", response_model=dict, summary="Revoke digital consent (Patient only)")
async def revoke_consent(
    consent_id: uuid.UUID,
    db: DB,
    user: CurrentUser,
):
    """
    Immediately revokes an active consent while preserving audit logs and
    historical clinical records.
    """
    consent = await ConsentService(db).revoke_consent(user, consent_id)
    return ok(ConsentOut.model_validate(consent), "Digital access consent revoked successfully")
