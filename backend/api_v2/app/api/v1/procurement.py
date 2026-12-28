"""MediNexus AI API v2 - Central Procurement Router."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.db.session import get_db
from app.models.user import Role, User
from app.schemas.procurement import (
    GoodsReceivedNoteOut,
    GrnCreateIn,
    HospitalStoreStockOut,
    PurchaseOrderCreateIn,
    PurchaseOrderOut,
    PurchaseRequisitionOut,
    PurchaseReturnCreateIn,
    PurchaseReturnOut,
    RequisitionCreateIn,
    RequisitionRejectIn,
    VendorCreateIn,
    VendorOut,
)
from app.services.procurement import ProcurementService

router = APIRouter()


@router.get("/vendors", response_model=list[VendorOut], summary="List Procurement Vendors")
async def list_vendors(
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[VendorOut]:
    return await ProcurementService(db).list_vendors(current_user)


@router.post("/vendors", response_model=VendorOut, status_code=status.HTTP_201_CREATED, summary="Register Vendor")
async def create_vendor(
    payload: VendorCreateIn,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VendorOut:
    return await ProcurementService(db).create_vendor(current_user, payload)


@router.get("/requisitions", response_model=list[PurchaseRequisitionOut], summary="List Purchase Requisitions")
async def list_requisitions(
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PurchaseRequisitionOut]:
    return await ProcurementService(db).list_requisitions(current_user)


@router.post("/requisitions", response_model=PurchaseRequisitionOut, status_code=status.HTTP_201_CREATED, summary="Submit Purchase Requisition")
async def create_requisition(
    payload: RequisitionCreateIn,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.DOCTOR, Role.NURSE, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PurchaseRequisitionOut:
    return await ProcurementService(db).create_requisition(current_user, payload)


@router.post("/requisitions/{req_id}/approve", response_model=PurchaseRequisitionOut, summary="Approve Purchase Requisition")
async def approve_requisition(
    req_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PurchaseRequisitionOut:
    return await ProcurementService(db).approve_requisition(current_user, req_id)


@router.post("/requisitions/{req_id}/reject", response_model=PurchaseRequisitionOut, summary="Reject Purchase Requisition")
async def reject_requisition(
    req_id: uuid.UUID,
    payload: RequisitionRejectIn,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PurchaseRequisitionOut:
    return await ProcurementService(db).reject_requisition(current_user, req_id, payload)


@router.get("/orders", response_model=list[PurchaseOrderOut], summary="List Purchase Orders")
async def list_purchase_orders(
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PurchaseOrderOut]:
    return await ProcurementService(db).list_purchase_orders(current_user)


@router.post("/orders", response_model=PurchaseOrderOut, status_code=status.HTTP_201_CREATED, summary="Issue Purchase Order")
async def create_purchase_order(
    payload: PurchaseOrderCreateIn,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PurchaseOrderOut:
    return await ProcurementService(db).create_purchase_order(current_user, payload)


@router.post("/orders/{po_id}/grn", response_model=GoodsReceivedNoteOut, status_code=status.HTTP_201_CREATED, summary="Record Partial/Complete GRN & Update Stock")
async def record_grn(
    po_id: uuid.UUID,
    payload: GrnCreateIn,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GoodsReceivedNoteOut:
    return await ProcurementService(db).record_grn(current_user, po_id, payload)


@router.post("/returns", response_model=PurchaseReturnOut, status_code=status.HTTP_201_CREATED, summary="Record Vendor Purchase Return / Discrepancy")
async def create_purchase_return(
    payload: PurchaseReturnCreateIn,
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PurchaseReturnOut:
    return await ProcurementService(db).create_purchase_return(current_user, payload)


@router.get("/store-stock", response_model=list[HospitalStoreStockOut], summary="List Hospital Store Stock")
async def list_store_stock(
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[HospitalStoreStockOut]:
    return await ProcurementService(db).list_store_stock(current_user)


@router.get("/grns", response_model=list[GoodsReceivedNoteOut], summary="List Goods Received Notes")
async def list_grns(
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[GoodsReceivedNoteOut]:
    return await ProcurementService(db).list_grns(current_user)


@router.get("/returns", response_model=list[PurchaseReturnOut], summary="List Purchase Returns")
async def list_purchase_returns(
    current_user: Annotated[User, Depends(require_roles(Role.HOSPITAL_ADMIN, Role.PHARMACY_ADMIN, Role.SYSTEM_ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PurchaseReturnOut]:
    return await ProcurementService(db).list_returns(current_user)
