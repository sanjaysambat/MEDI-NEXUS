"""MediNexus AI API v2 - Read-Only Patient Digital Twin Router."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.digital_twin import (
    DigitalTwinScenarioEnvelope,
    DigitalTwinScenarioRequest,
    DigitalTwinSummaryEnvelope,
)
from app.services.digital_twin import DigitalTwinService

router = APIRouter()


@router.get(
    "/patient/me/summary",
    response_model=DigitalTwinSummaryEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Patient Digital Twin Summary (Read-Only)",
    description=(
        "Return a read-only digital twin summary derived strictly from persisted "
        "clinical records and analytics for the authenticated patient."
    ),
)
async def get_patient_digital_twin_summary(
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DigitalTwinSummaryEnvelope:
    """Return read-only digital twin summary for the authenticated patient."""
    payload = await DigitalTwinService(db).get_patient_summary(current_user)
    return DigitalTwinSummaryEnvelope(success=True, data=payload)


@router.post(
    "/patient/me/scenarios",
    response_model=DigitalTwinScenarioEnvelope,
    status_code=status.HTTP_200_OK,
    summary="Patient Digital Twin Scenario Simulation (Read-Only)",
    description=(
        "Run a non-mutating decision-support workflow scenario grounded strictly "
        "in persisted patient risk records."
    ),
)
async def simulate_patient_digital_twin_scenarios(
    payload_in: DigitalTwinScenarioRequest,
    current_user: Annotated[User, Depends(require_roles(Role.PATIENT))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DigitalTwinScenarioEnvelope:
    """Simulate a read-only patient care workflow scenario."""
    payload = await DigitalTwinService(db).simulate_scenarios(
        current_user,
        scenario=payload_in.scenario,
    )
    return DigitalTwinScenarioEnvelope(success=True, data=payload)
