"""MediNexus AI API v2 - Phase 21 DICOMweb / PACS Integration Foundation.

Defines clean QIDO-RS (Query), WADO-RS (Retrieve), and STOW-RS (Store) adapter interfaces
backed by encrypted MedicalDocument vault storage and strict RBAC/tenant isolation.
Never invents PACS connectivity or remote imaging study results when unconfigured.
"""

from abc import ABC, abstractmethod
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.audit import AuditLog
from app.models.enterprise_integration import DicomStudyLink
from app.models.imaging import MedicalDocument
from app.models.user import Role, User
from app.schemas.enterprise_integration import (
    DicomPacsStatusOut,
    DicomStudyLinkOut,
    DicomStudyRegisterIn,
)
from app.services.imaging import ImagingService
from app.services.telemetry_observability import IntegrationObservabilityService


class BaseDicomWebAdapter(ABC):
    """Abstract DICOMweb (PS3.18) adapter for QIDO-RS, WADO-RS, and STOW-RS."""

    @abstractmethod
    def status_report(self) -> DicomPacsStatusOut:
        pass

    @abstractmethod
    async def qido_search_studies(self, *, study_uid: str | None = None, modality: str | None = None) -> dict[str, Any]:
        pass

    @abstractmethod
    async def stow_stage_instance(self, *, study_uid: str, document_id: uuid.UUID) -> dict[str, Any]:
        pass


class DicomWebPacsAdapter(BaseDicomWebAdapter):
    """Configured DICOMweb client boundary; refuses to fake remote PACS transfers if unconfigured."""

    def status_report(self) -> DicomPacsStatusOut:
        settings = get_settings()
        base = (settings.DICOMWEB_BASE_URL or "").strip().rstrip("/")
        configured = bool(base)
        return DicomPacsStatusOut(
            configured=configured,
            status="SANDBOX_READY" if configured else "PACS_UNCONFIGURED",
            supported_protocols=["QIDO-RS", "WADO-RS", "STOW-RS"],
            qido_url=f"{base}{settings.DICOMWEB_QIDO_PATH}" if configured else None,
            wado_url=f"{base}{settings.DICOMWEB_WADO_PATH}" if configured else None,
            stow_url=f"{base}{settings.DICOMWEB_STOW_PATH}" if configured else None,
            requirements=[
                "DICOMWEB_BASE_URL (HTTPS DICOMweb PS3.18 endpoint)",
                "DICOMWEB_AUTH_TOKEN or OAuth2/mTLS PACS gateway credential",
                "AE Title & institutional network allowlist verification",
            ],
            notice=(
                "External PACS endpoint configured for DICOMweb staging."
                if configured
                else "External PACS server is not configured (DICOMWEB_BASE_URL unset). Local encrypted vault storage remains active."
            ),
        )

    async def qido_search_studies(self, *, study_uid: str | None = None, modality: str | None = None) -> dict[str, Any]:
        rep = self.status_report()
        if not rep.configured:
            return {
                "remote_pacs_queried": False,
                "status": "PACS_UNCONFIGURED",
                "studies": [],
                "notice": rep.notice,
            }
        return {
            "remote_pacs_queried": False,
            "status": "EXTERNAL_TRANSPORT_DEFERRED",
            "qido_endpoint": rep.qido_url,
            "studies": [],
            "notice": "QIDO-RS remote HTTP call deferred until PACS network peering is active.",
        }

    async def stow_stage_instance(self, *, study_uid: str, document_id: uuid.UUID) -> dict[str, Any]:
        rep = self.status_report()
        if not rep.configured:
            return {
                "stowed": False,
                "sync_status": "PACS_UNCONFIGURED",
                "notice": rep.notice,
            }
        return {
            "stowed": False,
            "sync_status": "QUEUED",
            "stow_endpoint": rep.stow_url,
            "notice": "DICOM instance queued for outbound STOW-RS relay; encrypted local vault holds authoritative bytes.",
        }


class DicomPacsService:
    """Service managing DICOM study metadata links & WADO-RS vault retrieval with strict authorization."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.imaging = ImagingService(db)
        self.adapter = DicomWebPacsAdapter()
        self.telemetry = IntegrationObservabilityService(db)

    def get_pacs_status(self) -> DicomPacsStatusOut:
        return self.adapter.status_report()

    async def register_study_link(
        self, actor: User, payload: DicomStudyRegisterIn
    ) -> DicomStudyLinkOut:
        if actor.effective_role not in (
            Role.RADIOLOGIST,
            Role.DOCTOR,
            Role.HOSPITAL_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized radiology/medical staff may register DICOMweb study links",
            )

        doc = await self.db.get(MedicalDocument, payload.document_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="MedicalDocument not found")

        await self.imaging._verify_document_access(actor, doc)
        hids = await self.imaging._document_hospital_ids(doc)
        hospital_id = next(iter(hids), None)

        stow_res = await self.adapter.stow_stage_instance(
            study_uid=payload.study_instance_uid, document_id=doc.id
        )
        link = DicomStudyLink(
            id=uuid.uuid4(),
            document_id=doc.id,
            patient_id=doc.patient_id,
            hospital_id=hospital_id,
            study_instance_uid=payload.study_instance_uid.strip(),
            series_instance_uid=payload.series_instance_uid.strip() if payload.series_instance_uid else None,
            sop_instance_uid=payload.sop_instance_uid.strip() if payload.sop_instance_uid else None,
            modality=payload.modality.strip().upper(),
            pacs_endpoint_label="CONFIGURED" if self.adapter.status_report().configured else "UNCONFIGURED",
            sync_status=stow_res["sync_status"],
            study_metadata_json=payload.study_metadata,
            created_by_user_id=actor.id,
        )
        self.db.add(link)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="DICOM study/SOP instance link already exists for this document or UID",
            ) from exc

        await self.telemetry.record_outcome(
            "DICOMWEB_PACS",
            status="SANDBOX_READY" if self.adapter.status_report().configured else "UNCONFIGURED",
        )
        self.db.add(
            AuditLog(
                id=uuid.uuid4(),
                user_id=actor.id,
                action="DICOMWEB_STUDY_LINK_CREATED",
                entity_type="dicom_study_links",
                entity_id=str(link.id),
                log_metadata={
                    "document_id": str(doc.id),
                    "modality": link.modality,
                    "sync_status": link.sync_status,
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(link)
        return DicomStudyLinkOut.model_validate(link)

    async def qido_list_links(
        self, actor: User, *, study_uid: str | None = None, modality: str | None = None
    ) -> dict[str, Any]:
        stmt = select(DicomStudyLink).order_by(desc(DicomStudyLink.created_at))
        if study_uid:
            stmt = stmt.where(DicomStudyLink.study_instance_uid == study_uid.strip())
        if modality:
            stmt = stmt.where(DicomStudyLink.modality == modality.strip().upper())

        rows = (await self.db.execute(stmt)).scalars().all()
        authorized: list[DicomStudyLinkOut] = []
        for row in rows:
            doc = await self.db.get(MedicalDocument, row.document_id)
            if doc and await self.imaging._can_access_document(actor, doc):
                authorized.append(DicomStudyLinkOut.model_validate(row))

        remote = await self.adapter.qido_search_studies(study_uid=study_uid, modality=modality)
        return {
            "local_vault_links": [a.model_dump() for a in authorized],
            "remote_pacs": remote,
        }

    async def wado_retrieve_document(
        self, actor: User, study_link_id: uuid.UUID
    ) -> tuple[MedicalDocument, bytes]:
        """WADO-RS compatible retrieval routed strictly through encrypted vault & authorization."""
        link = await self.db.get(DicomStudyLink, study_link_id)
        if not link:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="DICOM study link not found")
        return await self.imaging.get_document_for_download(actor, link.document_id)
