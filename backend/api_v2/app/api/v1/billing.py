"""MediNexus AI API v2 - Billing & Revenue Cycle Management (RCM) Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.billing import (
    BillingAdjustmentIn,
    BillingPaymentIn,
    BillingTransactionOut,
    InvoiceChargeIn,
    InvoiceCreateIn,
    PatientInvoiceOut,
)
from app.services.billing import BillingService

router = APIRouter()


@router.get(
    "/invoices",
    response_model=list[PatientInvoiceOut],
    status_code=status.HTTP_200_OK,
    summary="List Patient Invoices",
)
async def list_invoices(
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
                Role.PATIENT,
                Role.DOCTOR,
                Role.INSURANCE_AGENT,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    patient_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[PatientInvoiceOut]:
    service = BillingService(db)
    return await service.list_invoices(
        current_user,
        patient_id=patient_id,
        status_filter=status_filter,
        limit=limit,
    )


@router.post(
    "/invoices",
    response_model=PatientInvoiceOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create Patient Invoice with Optional Itemized Charges & Insurance Linkage",
)
async def create_invoice(
    payload: InvoiceCreateIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientInvoiceOut:
    service = BillingService(db)
    return await service.create_invoice(current_user, payload)


@router.get(
    "/invoices/{invoice_id}",
    response_model=PatientInvoiceOut,
    status_code=status.HTTP_200_OK,
    summary="Get Patient Invoice & Ledger Summary",
)
async def get_invoice(
    invoice_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
                Role.PATIENT,
                Role.DOCTOR,
                Role.INSURANCE_AGENT,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientInvoiceOut:
    service = BillingService(db)
    return await service.get_invoice(current_user, invoice_id)


@router.post(
    "/invoices/{invoice_id}/charges",
    response_model=PatientInvoiceOut,
    status_code=status.HTTP_200_OK,
    summary="Add Itemized Clinical or Service Charge to Invoice",
)
async def add_invoice_charge(
    invoice_id: uuid.UUID,
    payload: InvoiceChargeIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientInvoiceOut:
    service = BillingService(db)
    return await service.add_charge(current_user, invoice_id, payload)


@router.post(
    "/invoices/{invoice_id}/issue",
    response_model=PatientInvoiceOut,
    status_code=status.HTTP_200_OK,
    summary="Issue Draft Invoice for Settlement",
)
async def issue_invoice(
    invoice_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientInvoiceOut:
    service = BillingService(db)
    return await service.issue_invoice(current_user, invoice_id)


@router.post(
    "/invoices/{invoice_id}/payments",
    response_model=PatientInvoiceOut,
    status_code=status.HTTP_200_OK,
    summary="Record Patient or Insurer Payment with Idempotency & Concurrency Protection",
)
async def record_invoice_payment(
    invoice_id: uuid.UUID,
    payload: BillingPaymentIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientInvoiceOut:
    service = BillingService(db)
    return await service.record_payment(current_user, invoice_id, payload)


@router.post(
    "/invoices/{invoice_id}/adjustments",
    response_model=PatientInvoiceOut,
    status_code=status.HTTP_200_OK,
    summary="Issue Authorized Credit Note, Refund, or Adjustment",
)
async def record_invoice_adjustment(
    invoice_id: uuid.UUID,
    payload: BillingAdjustmentIn,
    current_user: Annotated[
        User,
        Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PatientInvoiceOut:
    service = BillingService(db)
    return await service.apply_adjustment_or_refund(current_user, invoice_id, payload)


@router.get(
    "/invoices/{invoice_id}/transactions",
    response_model=list[BillingTransactionOut],
    status_code=status.HTTP_200_OK,
    summary="Get Immutable Financial Transaction Ledger for Invoice",
)
async def list_invoice_transactions(
    invoice_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(
            require_roles(
                Role.HOSPITAL_ADMIN,
                Role.SYSTEM_ADMIN,
                Role.PATIENT,
                Role.DOCTOR,
                Role.INSURANCE_AGENT,
            )
        ),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[BillingTransactionOut]:
    service = BillingService(db)
    return await service.list_transactions(current_user, invoice_id)
