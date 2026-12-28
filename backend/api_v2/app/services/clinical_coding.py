"""MediNexus AI API v2 - Structured Clinical Coding (ICD-10, SNOMED CT, LOINC) Service.

Validates terminology syntax, versioned code-system URIs, and explicit license/dataset boundaries.
Never fabricates clinical terminology codes.
"""

import re
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.appointment import Appointment
from app.models.core_clinical import (
    ClinicalCodeLink,
    TerminologyCodeSystem,
    TerminologyConcept,
)
from app.models.diagnostic_order import LabOrder
from app.models.diagnostic_report import LabResult
from app.models.doctor import DoctorProfile
from app.models.lab_test import LabTest
from app.models.laboratory import Laboratory
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.models.vitals import PatientVital
from app.schemas.clinical_coding import (
    ClinicalCodeLinkCreate,
    ClinicalCodeLinkOut,
    CodedEntityType,
    TerminologyCatalogSearchResponse,
    TerminologyCodeSystemOut,
    TerminologyConceptCreate,
    TerminologyConceptOut,
    TerminologySystemKey,
)
from app.services.clinical_access import ClinicalAccessHelper

ICD10_PATTERN = re.compile(r"^[A-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?$")
SNOMED_PATTERN = re.compile(r"^[1-9][0-9]{5,17}$")
LOINC_PATTERN = re.compile(r"^([0-9]{1,7})-([0-9])$")

STANDARD_CODE_SYSTEM_METADATA: tuple[dict, ...] = (
    {
        "system_key": TerminologySystemKey.ICD10.value,
        "system_uri": "http://hl7.org/fhir/sid/icd-10",
        "name": "WHO International Classification of Diseases, 10th Revision (ICD-10 / ICD-10-CM)",
        "version": "2019",
        "publisher": "World Health Organization (WHO)",
        "license_required": True,
        "dataset_status": "LICENSED_DATASET_REQUIRED",
        "license_notice": (
            "Full ICD-10 / ICD-10-CM release files require WHO / national licensing or authorized "
            "distribution import. Local codes must be imported via authorized administrator feed."
        ),
    },
    {
        "system_key": TerminologySystemKey.SNOMED_CT.value,
        "system_uri": "http://snomed.info/sct",
        "name": "SNOMED Clinical Terms (SNOMED CT)",
        "version": "International Edition",
        "publisher": "SNOMED International",
        "license_required": True,
        "dataset_status": "LICENSED_DATASET_REQUIRED",
        "license_notice": (
            "SNOMED CT RF2 content requires an active SNOMED International Affiliate License or "
            "NRC / external FHIR Terminology Server integration before local concept lookup."
        ),
    },
    {
        "system_key": TerminologySystemKey.LOINC.value,
        "system_uri": "http://loinc.org",
        "name": "Logical Observation Identifiers Names and Codes (LOINC)",
        "version": "2.77+",
        "publisher": "Regenstrief Institute, Inc.",
        "license_required": True,
        "dataset_status": "LICENSED_DATASET_REQUIRED",
        "license_notice": (
            "LOINC table distribution requires acceptance of the Regenstrief LOINC License Agreement "
            "or authorized terminology gateway sync."
        ),
    },
)


def verify_loinc_mod10(code: str) -> bool:
    """Verify LOINC syntax and ISO 7064 / Luhn Mod-10 check digit."""
    m = LOINC_PATTERN.match(code)
    if not m:
        return False
    body, check_digit_str = m.group(1), m.group(2)
    total = 0
    for idx, ch in enumerate(reversed(body)):
        digit = int(ch)
        if idx % 2 == 0:
            doubled = digit * 2
            total += doubled // 10 + doubled % 10
        else:
            total += digit
    expected = (10 - (total % 10)) % 10
    return int(check_digit_str) == expected


def validate_terminology_code(system_key: TerminologySystemKey, raw_code: str) -> str:
    """Validate syntax & check digit format for ICD-10, SNOMED CT, and LOINC identifiers."""
    code = raw_code.strip().upper() if system_key == TerminologySystemKey.ICD10 else raw_code.strip()
    if system_key == TerminologySystemKey.ICD10:
        if not ICD10_PATTERN.match(code):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid ICD-10 code format (expected e.g. category Letter+2 chars and optional .subdivision)",
            )
        return code
    if system_key == TerminologySystemKey.SNOMED_CT:
        if not SNOMED_PATTERN.match(code):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid SNOMED CT SCTID format (expected 6 to 18 numeric digits, non-zero leading)",
            )
        return code
    if system_key == TerminologySystemKey.LOINC:
        if not verify_loinc_mod10(code):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid LOINC identifier or Mod-10 check digit",
            )
        return code
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=f"Unsupported terminology system '{system_key}'",
    )


class ClinicalCodingService:
    """Service managing terminology systems, licensed concept catalogs, and record code links."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.access = ClinicalAccessHelper(db)

    async def ensure_code_systems_registered(self) -> list[TerminologyCodeSystem]:
        """Ensure standard ICD-10, SNOMED CT, and LOINC system metadata rows exist (no fake codes)."""
        existing = {
            row.system_key: row
            for row in (await self.db.execute(select(TerminologyCodeSystem))).scalars().all()
        }
        created = False
        for meta in STANDARD_CODE_SYSTEM_METADATA:
            if meta["system_key"] not in existing:
                row = TerminologyCodeSystem(id=uuid.uuid4(), **meta)
                self.db.add(row)
                existing[meta["system_key"]] = row
                created = True
        if created:
            await self.db.commit()
        return list(existing.values())

    async def list_code_systems(self) -> list[TerminologyCodeSystemOut]:
        systems = await self.ensure_code_systems_registered()
        out: list[TerminologyCodeSystemOut] = []
        for sys_row in sorted(systems, key=lambda s: s.system_key):
            cnt = await self.db.scalar(
                select(func.count(TerminologyConcept.id)).where(
                    TerminologyConcept.code_system_id == sys_row.id,
                    TerminologyConcept.is_active.is_(True),
                )
            )
            item = TerminologyCodeSystemOut.model_validate(sys_row)
            item.imported_concept_count = int(cnt or 0)
            out.append(item)
        return out

    async def search_concepts(
        self,
        *,
        system_key: TerminologySystemKey | None = None,
        concept_domain: CodedEntityType | None = None,
        query: str | None = None,
        limit: int = 50,
    ) -> TerminologyCatalogSearchResponse:
        systems = await self.ensure_code_systems_registered()
        stmt = select(TerminologyConcept).where(TerminologyConcept.is_active.is_(True))
        if system_key is not None:
            stmt = stmt.where(TerminologyConcept.system_key == system_key.value)
        if concept_domain is not None:
            stmt = stmt.where(TerminologyConcept.concept_domain == concept_domain.value)
        if query and query.strip():
            term = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    TerminologyConcept.code.ilike(term),
                    TerminologyConcept.display.ilike(term),
                )
            )
        total = int(
            (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        )
        rows = (
            await self.db.execute(
                stmt.order_by(TerminologyConcept.system_key, TerminologyConcept.code).limit(limit)
            )
        ).scalars().all()
        notices = [
            {
                "system_key": s.system_key,
                "dataset_status": s.dataset_status,
                "license_notice": s.license_notice,
            }
            for s in sorted(systems, key=lambda r: r.system_key)
        ]
        return TerminologyCatalogSearchResponse(
            items=[TerminologyConceptOut.model_validate(r) for r in rows],
            total=total,
            license_notices=notices,
        )

    async def import_concept(
        self, actor: User, payload: TerminologyConceptCreate
    ) -> TerminologyConceptOut:
        """Import a licensed/verified terminology concept into the local catalog."""
        if actor.effective_role not in (Role.SYSTEM_ADMIN, Role.QUALITY_ADMIN, Role.LAB_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized administrators or laboratory leads may import terminology concepts",
            )

        await self.ensure_code_systems_registered()
        normalized_code = validate_terminology_code(payload.system_key, payload.code)
        code_system = await self.db.scalar(
            select(TerminologyCodeSystem).where(
                TerminologyCodeSystem.system_key == payload.system_key.value
            )
        )
        if not code_system:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Code system registration missing",
            )

        concept = TerminologyConcept(
            id=uuid.uuid4(),
            code_system_id=code_system.id,
            system_key=payload.system_key.value,
            code=normalized_code,
            version=payload.version.strip(),
            display=payload.display.strip(),
            concept_domain=payload.concept_domain.value,
            is_active=True,
            source_reference=payload.source_reference.strip(),
        )
        code_system.dataset_status = "IMPORTED_LOCAL"
        self.db.add(concept)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Concept with this system, code, and version already exists",
            ) from exc

        await self.access.log_audit(
            actor.id,
            "TERMINOLOGY_CONCEPT_IMPORTED",
            "terminology_concept",
            str(concept.id),
            {
                "system_key": concept.system_key,
                "code": concept.code,
                "version": concept.version,
            },
        )
        await self.db.commit()
        await self.db.refresh(concept)
        return TerminologyConceptOut.model_validate(concept)

    async def _resolve_target_entity(
        self, actor: User, entity_type: CodedEntityType, entity_id: uuid.UUID
    ) -> uuid.UUID | None:
        """Verify target entity exists and actor holds clinical/facility access; returns patient_id if patient-bound."""
        role = actor.effective_role

        if entity_type in (CodedEntityType.DIAGNOSIS, CodedEntityType.PROCEDURE):
            rec = await self.db.get(MedicalRecord, entity_id)
            if rec:
                await self.access.enforce_patient_clinical_access(
                    actor, rec.patient_id, hospital_id=rec.hospital_id
                )
                return rec.patient_id
            if entity_type == CodedEntityType.PROCEDURE:
                appt = await self.db.get(Appointment, entity_id)
                if appt:
                    pat = await self.db.scalar(
                        select(PatientProfile).where(
                            PatientProfile.user_id == appt.patient_user_id
                        )
                    )
                    if not pat:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail="Appointment patient profile not found",
                        )
                    doc = await self.db.get(
                        DoctorProfile, appt.doctor_id
                    ) if appt.doctor_id else None
                    await self.access.enforce_patient_clinical_access(
                        actor, pat.id, hospital_id=doc.hospital_id if doc else None
                    )
                    return pat.id
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Target {entity_type.value.lower()} record not found",
            )

        if entity_type == CodedEntityType.OBSERVATION:
            vit = await self.db.get(PatientVital, entity_id)
            if not vit:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target vital observation not found",
                )
            await self.access.enforce_patient_clinical_access(
                actor, vit.patient_id, hospital_id=vit.hospital_id
            )
            return vit.patient_id

        if entity_type == CodedEntityType.LAB_TEST:
            test = await self.db.get(LabTest, entity_id)
            if not test:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target laboratory test catalog entry not found",
                )
            if role == Role.LAB_ADMIN:
                lab_ids = await self.access.get_assigned_lab_ids(actor)
                if test.laboratory_id and test.laboratory_id not in lab_ids:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cannot code laboratory test belonging to another laboratory",
                    )
            return None

        if entity_type == CodedEntityType.LAB_RESULT:
            res = await self.db.get(LabResult, entity_id)
            if not res:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target laboratory result not found",
                )
            order = await self.db.get(LabOrder, res.lab_order_id)
            if not order:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Parent laboratory order not found",
                )
            if role == Role.LAB_ADMIN:
                lab_ids = await self.access.get_assigned_lab_ids(actor)
                if not order.laboratory_id or order.laboratory_id not in lab_ids:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Cross-laboratory coding is forbidden",
                    )
            else:
                await self.access.enforce_patient_clinical_access(actor, order.patient_id)
            return order.patient_id

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Unsupported coded entity type",
        )

    async def link_code(
        self, actor: User, payload: ClinicalCodeLinkCreate
    ) -> ClinicalCodeLinkOut:
        """Link a validated ICD-10, SNOMED CT, or LOINC code to a clinical entity."""
        role = actor.effective_role
        if role not in (
            Role.DOCTOR,
            Role.LAB_ADMIN,
            Role.HOSPITAL_ADMIN,
            Role.QUALITY_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only authorized clinicians, laboratory staff, or administrators may attach structured clinical codes",
            )

        await self.ensure_code_systems_registered()
        normalized_code = validate_terminology_code(payload.system_key, payload.code)
        code_system = await self.db.scalar(
            select(TerminologyCodeSystem).where(
                TerminologyCodeSystem.system_key == payload.system_key.value
            )
        )
        if not code_system:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Terminology code system metadata not found",
            )

        patient_id = await self._resolve_target_entity(
            actor, payload.entity_type, payload.entity_id
        )
        version = (payload.code_version or code_system.version).strip()

        matched_concept = await self.db.scalar(
            select(TerminologyConcept).where(
                TerminologyConcept.system_key == payload.system_key.value,
                TerminologyConcept.code == normalized_code,
                TerminologyConcept.version == version,
                TerminologyConcept.is_active.is_(True),
            )
        )
        if matched_concept is None:
            matched_concept = await self.db.scalar(
                select(TerminologyConcept).where(
                    TerminologyConcept.system_key == payload.system_key.value,
                    TerminologyConcept.code == normalized_code,
                    TerminologyConcept.is_active.is_(True),
                )
            )

        link = ClinicalCodeLink(
            id=uuid.uuid4(),
            patient_id=patient_id,
            entity_type=payload.entity_type.value,
            entity_id=payload.entity_id,
            system_key=payload.system_key.value,
            system_uri=code_system.system_uri,
            code=normalized_code,
            code_version=matched_concept.version if matched_concept else version,
            display=matched_concept.display if matched_concept else payload.display.strip(),
            concept_id=matched_concept.id if matched_concept else None,
            verification_status=(
                "CATALOG_VERIFIED"
                if matched_concept is not None
                else "FORMAT_VALIDATED_UNLICENSED"
            ),
            created_by_user_id=actor.id,
        )
        self.db.add(link)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This terminology code is already linked to the target entity",
            ) from exc

        await self.access.log_audit(
            actor.id,
            "CLINICAL_CODE_LINKED",
            "clinical_code_link",
            str(link.id),
            {
                "entity_type": link.entity_type,
                "entity_id": str(link.entity_id),
                "system_key": link.system_key,
                "code": link.code,
                "verification_status": link.verification_status,
            },
        )
        await self.db.commit()
        await self.db.refresh(link)
        return ClinicalCodeLinkOut.model_validate(link)

    async def list_links(
        self,
        actor: User,
        *,
        patient_id: uuid.UUID | None = None,
        entity_type: CodedEntityType | None = None,
        entity_id: uuid.UUID | None = None,
        system_key: TerminologySystemKey | None = None,
        limit: int = 100,
    ) -> list[ClinicalCodeLinkOut]:
        role = actor.effective_role
        stmt = select(ClinicalCodeLink)

        if patient_id is not None:
            await self.access.enforce_patient_clinical_access(actor, patient_id)
            stmt = stmt.where(ClinicalCodeLink.patient_id == patient_id)
        elif entity_type is not None and entity_id is not None:
            await self._resolve_target_entity(actor, entity_type, entity_id)
            stmt = stmt.where(
                ClinicalCodeLink.entity_type == entity_type.value,
                ClinicalCodeLink.entity_id == entity_id,
            )
        elif role == Role.PATIENT:
            pat = await self.access.get_patient_by_user_or_404(actor.id)
            stmt = stmt.where(ClinicalCodeLink.patient_id == pat.id)
        elif role == Role.LAB_ADMIN:
            stmt = stmt.where(
                ClinicalCodeLink.entity_type.in_(
                    [CodedEntityType.LAB_TEST.value, CodedEntityType.LAB_RESULT.value]
                )
            )
        elif role not in (Role.SYSTEM_ADMIN, Role.HOSPITAL_ADMIN, Role.DOCTOR, Role.QUALITY_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Specify patient_id or authorized entity reference to list clinical codes",
            )
        elif role in (Role.HOSPITAL_ADMIN, Role.DOCTOR) and patient_id is None and entity_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="patient_id or entity_type+entity_id query parameter is required",
            )

        if entity_type is not None:
            stmt = stmt.where(ClinicalCodeLink.entity_type == entity_type.value)
        if entity_id is not None:
            stmt = stmt.where(ClinicalCodeLink.entity_id == entity_id)
        if system_key is not None:
            stmt = stmt.where(ClinicalCodeLink.system_key == system_key.value)

        rows = (
            await self.db.execute(
                stmt.order_by(desc(ClinicalCodeLink.created_at)).limit(limit)
            )
        ).scalars().all()
        return [ClinicalCodeLinkOut.model_validate(r) for r in rows]

    async def delete_link(self, actor: User, link_id: uuid.UUID) -> None:
        role = actor.effective_role
        if role not in (
            Role.DOCTOR,
            Role.LAB_ADMIN,
            Role.HOSPITAL_ADMIN,
            Role.QUALITY_ADMIN,
            Role.SYSTEM_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Unauthorized role to remove clinical code links",
            )
        link = await self.db.get(ClinicalCodeLink, link_id)
        if not link:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Clinical code link not found",
            )
        await self._resolve_target_entity(
            actor, CodedEntityType(link.entity_type), link.entity_id
        )
        await self.db.delete(link)
        await self.access.log_audit(
            actor.id,
            "CLINICAL_CODE_UNLINKED",
            "clinical_code_link",
            str(link_id),
            {"system_key": link.system_key, "code": link.code},
        )
        await self.db.commit()
