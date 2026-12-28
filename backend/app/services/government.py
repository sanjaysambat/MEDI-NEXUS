import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, Forbidden, NotFound
from app.models.base import utcnow
from app.models.production import (
    GovernmentHealthResource,
    GovernmentScheme,
    GovernmentSchemeRevision,
)
from app.models.user import Role, User
from app.repositories.domain import HospitalRepository
from app.repositories.government import GovernmentRepository
from app.schemas.government import (
    EligibilityCheckOut,
    EligibilityCheckRequest,
    GovernmentResourceCreate,
    GovernmentResourceOut,
    GovernmentSchemeCreate,
    GovernmentSchemeOut,
    GovernmentSchemeRevisionOut,
    GovernmentSchemeUpdate,
    SchemeVerificationUpdate,
)
from app.services.audit import AuditService


class GovernmentService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = GovernmentRepository(db)

    async def list_schemes(
        self,
        user: User,
        *,
        page: int,
        limit: int,
        search: str | None,
        category: str | None,
        region: str | None,
        target_group: str | None,
        include_inactive: bool,
    ) -> tuple[list[GovernmentSchemeOut], int]:
        if include_inactive and user.role != Role.SYSTEM_ADMIN:
            raise Forbidden()
        rows, total = await self.repo.schemes(
            page=page,
            limit=limit,
            search=search,
            category=category,
            region=region,
            target_group=target_group,
            include_inactive=include_inactive,
        )
        return [self._scheme_out(row) for row in rows], total

    async def get_scheme(self, user: User, scheme_id: uuid.UUID) -> GovernmentSchemeOut:
        scheme = await self.repo.scheme(scheme_id)
        if scheme is None or (
            user.role != Role.SYSTEM_ADMIN
            and (not scheme.active_status or scheme.scheme_status != "ACTIVE")
        ):
            raise NotFound("Government health scheme")
        return self._scheme_out(scheme)

    async def create_scheme(
        self, user: User, data: GovernmentSchemeCreate
    ) -> GovernmentSchemeOut:
        self._require_admin(user)
        scheme = GovernmentScheme(
            name=data.name,
            description=data.description,
            eligibility=data.eligibility,
            benefits=data.benefits,
            category=data.category,
            target_group=data.target_group,
            state_or_region=data.state_or_region,
            official_reference_url=str(data.official_reference_url) if data.official_reference_url else None,
            verification_status=data.verification_status,
            last_verified_at=data.last_verified_at,
            effective_date=data.effective_date,
            eligibility_rules=self._dump_rules(data),
            required_documents=self._dump_documents(data),
            application_guidance=data.application_guidance,
            active_status=data.scheme_status == "ACTIVE",
            scheme_status=data.scheme_status,
            version=1,
            updated_by_user_id=user.id,
            scheme_metadata=data.scheme_metadata,
        )
        self.db.add(scheme)
        await self.db.flush()
        await self._save_revision(scheme, user.id)
        await AuditService(self.db).log(
            user.id, "SCHEME_CREATED", "government_scheme", str(scheme.id)
        )
        if scheme.verification_status == "VERIFIED":
            await AuditService(self.db).log(
                user.id, "SCHEME_VERIFIED", "government_scheme", str(scheme.id)
            )
        return self._scheme_out(scheme)

    async def update_scheme(
        self, user: User, scheme_id: uuid.UUID, data: GovernmentSchemeUpdate
    ) -> GovernmentSchemeOut:
        self._require_admin(user)
        scheme = await self.repo.scheme(scheme_id)
        if scheme is None:
            raise NotFound("Government health scheme")
        await self._ensure_current_revision(scheme, user.id)
        source_changed = (
            scheme.official_reference_url
            != (str(data.official_reference_url) if data.official_reference_url else None)
        )
        verification_changed_to_verified = (
            scheme.verification_status != "VERIFIED"
            and data.verification_status == "VERIFIED"
        )
        scheme.name = data.name
        scheme.description = data.description
        scheme.eligibility = data.eligibility
        scheme.benefits = data.benefits
        scheme.category = data.category
        scheme.target_group = data.target_group
        scheme.state_or_region = data.state_or_region
        scheme.official_reference_url = (
            str(data.official_reference_url) if data.official_reference_url else None
        )
        scheme.verification_status = data.verification_status
        scheme.last_verified_at = data.last_verified_at
        scheme.effective_date = data.effective_date
        scheme.eligibility_rules = self._dump_rules(data)
        scheme.required_documents = self._dump_documents(data)
        scheme.application_guidance = data.application_guidance
        scheme.scheme_status = data.scheme_status
        scheme.active_status = data.scheme_status == "ACTIVE"
        scheme.scheme_metadata = data.scheme_metadata
        scheme.updated_by_user_id = user.id
        scheme.version += 1
        await self._save_revision(scheme, user.id)
        if source_changed:
            await AuditService(self.db).log(
                user.id, "SCHEME_SOURCE_UPDATED", "government_scheme", str(scheme.id)
            )
        if verification_changed_to_verified:
            await AuditService(self.db).log(
                user.id, "SCHEME_VERIFIED", "government_scheme", str(scheme.id)
            )
        if not source_changed and not verification_changed_to_verified:
            await AuditService(self.db).log(
                user.id, "SCHEME_UPDATED", "government_scheme", str(scheme.id)
            )
        return self._scheme_out(scheme)

    async def update_verification(
        self,
        user: User,
        scheme_id: uuid.UUID,
        data: SchemeVerificationUpdate,
    ) -> GovernmentSchemeOut:
        self._require_admin(user)
        scheme = await self.repo.scheme(scheme_id)
        if scheme is None:
            raise NotFound("Government health scheme")
        if data.verification_status == "VERIFIED" and (
            scheme.official_reference_url is None or data.last_verified_at is None
        ):
            raise AppError(
                "VERIFICATION_EVIDENCE_REQUIRED",
                "A source URL and verification date are required to mark a scheme verified",
            )
        await self._ensure_current_revision(scheme, user.id)
        scheme.verification_status = data.verification_status
        scheme.last_verified_at = data.last_verified_at
        scheme.updated_by_user_id = user.id
        scheme.version += 1
        await self._save_revision(scheme, user.id)
        action = (
            "SCHEME_VERIFIED"
            if data.verification_status == "VERIFIED"
            else "SCHEME_SOURCE_UPDATED"
        )
        await AuditService(self.db).log(
            user.id,
            action,
            "government_scheme",
            str(scheme.id),
            {"verification_status": scheme.verification_status},
        )
        return self._scheme_out(scheme)

    async def revisions(
        self, user: User, scheme_id: uuid.UUID
    ) -> list[GovernmentSchemeRevisionOut]:
        await self.get_scheme(user, scheme_id)
        revisions = await self.repo.revisions(scheme_id)
        return [GovernmentSchemeRevisionOut.model_validate(item) for item in revisions]

    async def check_eligibility(
        self,
        user: User,
        scheme_id: uuid.UUID,
        data: EligibilityCheckRequest,
    ) -> EligibilityCheckOut:
        scheme = await self.repo.scheme(scheme_id)
        if scheme is None or (
            user.role != Role.SYSTEM_ADMIN
            and (not scheme.active_status or scheme.scheme_status != "ACTIVE")
        ):
            raise NotFound("Government health scheme")
        rules = scheme.eligibility_rules or {}
        if not rules:
            result = "RULES_NOT_CONFIGURED"
            explanations = [
                "No structured eligibility rules are configured for this information record."
            ]
        else:
            result, explanations = self._evaluate_rules(rules, data.inputs)
        await AuditService(self.db).log(
            user.id,
            "ELIGIBILITY_CHECKED",
            "government_scheme",
            str(scheme.id),
            {"result": result},
        )
        return EligibilityCheckOut(result=result, explanations=explanations)

    async def list_resources(
        self,
        user: User,
        *,
        page: int,
        limit: int,
        category: str | None,
        search: str | None,
        include_inactive: bool,
    ) -> tuple[list[GovernmentResourceOut], int]:
        if include_inactive and user.role != Role.SYSTEM_ADMIN:
            raise Forbidden()
        rows, total = await self.repo.resources(
            page=page,
            limit=limit,
            category=category,
            search=search,
            include_inactive=include_inactive,
        )
        return [self._resource_out(item) for item in rows], total

    async def create_resource(
        self, user: User, data: GovernmentResourceCreate
    ) -> GovernmentResourceOut:
        self._require_admin(user)
        resource = GovernmentHealthResource(
            title=data.title,
            category=data.category,
            description=data.description,
            official_reference_url=(
                str(data.official_reference_url) if data.official_reference_url else None
            ),
            source_name=data.source_name,
            last_verified_at=data.last_verified_at,
            verification_status=data.verification_status,
            active_status=data.active_status,
            updated_by_user_id=user.id,
        )
        self.db.add(resource)
        await self.db.flush()
        await AuditService(self.db).log(
            user.id,
            "GOVERNMENT_RESOURCE_UPDATED",
            "government_health_resource",
            str(resource.id),
            {"change": "created"},
        )
        return self._resource_out(resource)

    async def update_resource(
        self,
        user: User,
        resource_id: uuid.UUID,
        data: GovernmentResourceCreate,
    ) -> GovernmentResourceOut:
        self._require_admin(user)
        resource = await self.db.get(GovernmentHealthResource, resource_id)
        if resource is None:
            raise NotFound("Government health resource")
        resource.title = data.title
        resource.category = data.category
        resource.description = data.description
        resource.official_reference_url = (
            str(data.official_reference_url) if data.official_reference_url else None
        )
        resource.source_name = data.source_name
        resource.last_verified_at = data.last_verified_at
        resource.verification_status = data.verification_status
        resource.active_status = data.active_status
        resource.updated_by_user_id = user.id
        await AuditService(self.db).log(
            user.id,
            "GOVERNMENT_RESOURCE_UPDATED",
            "government_health_resource",
            str(resource.id),
        )
        return self._resource_out(resource)

    async def hospitals(
        self,
        *,
        page: int,
        limit: int,
        search: str | None,
        city: str | None,
        state: str | None,
        department_or_service: str | None,
        emergency: bool | None,
        latitude: float | None,
        longitude: float | None,
    ):
        rows, total = await HospitalRepository(self.db).list(
            page=page,
            limit=limit,
            search=search,
            emergency=emergency,
            city=city,
            specialty=department_or_service,
            state=state,
            verification="VERIFIED",
            hospital_type="GOVERNMENT",
        )
        output = []
        for hospital in rows:
            distance = None
            if (
                latitude is not None
                and longitude is not None
                and hospital.latitude is not None
                and hospital.longitude is not None
            ):
                distance = round(
                    _distance_km(
                        latitude, longitude, hospital.latitude, hospital.longitude
                    ),
                    1,
                )
            output.append(
                {
                    "id": hospital.id,
                    "name": hospital.name,
                    "type": hospital.type.value,
                    "distance_km": distance,
                    "emergency": hospital.emergency,
                    "departments": [
                        item for item in hospital.departments.split(",") if item
                    ],
                }
            )
        if latitude is not None and longitude is not None:
            output.sort(key=lambda item: (item["distance_km"] is None, item["distance_km"] or 0))
        return output, total

    @staticmethod
    def _evaluate_rules(rules: dict[str, Any], inputs: dict[str, Any]):
        explanations: list[str] = []
        missing = False
        mismatch = False
        for key, rule in rules.items():
            if not isinstance(rule, dict):
                continue
            label = str(rule.get("label") or key)
            if key not in inputs:
                explanations.append(f"Provide {label} to check this configured criterion.")
                missing = True
                continue
            value = inputs[key]
            input_type = rule.get("input_type", "text")
            if input_type == "number":
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    explanations.append(f"{label} must be entered as a number.")
                    mismatch = True
                    continue
                if rule.get("minimum") is not None and value < rule["minimum"]:
                    explanations.append(f"{label} is below the configured range.")
                    mismatch = True
                    continue
                if rule.get("maximum") is not None and value > rule["maximum"]:
                    explanations.append(f"{label} is above the configured range.")
                    mismatch = True
                    continue
            elif input_type == "boolean" and not isinstance(value, bool):
                explanations.append(f"{label} must be answered yes or no.")
                mismatch = True
                continue
            elif input_type == "text" and not isinstance(value, str):
                explanations.append(f"{label} must be entered as text.")
                mismatch = True
                continue
            allowed = rule.get("allowed_values")
            if allowed is not None and value not in allowed:
                explanations.append(f"{label} does not match the configured values.")
                mismatch = True
                continue
            explanations.append(f"{label} matches the configured information.")
        if mismatch:
            return "NOT_MATCHED", explanations
        if missing:
            return "MORE_INFORMATION_NEEDED", explanations
        if explanations:
            return "POTENTIALLY_ELIGIBLE", explanations
        return "RULES_NOT_CONFIGURED", ["No supported structured criteria are configured."]

    async def _save_revision(self, scheme: GovernmentScheme, user_id: uuid.UUID) -> None:
        revision = GovernmentSchemeRevision(
            scheme_id=scheme.id,
            version=scheme.version,
            effective_date=scheme.effective_date,
            snapshot=self._snapshot(scheme),
            updated_by_user_id=user_id,
        )
        self.db.add(revision)
        await self.db.flush()

    async def _ensure_current_revision(
        self, scheme: GovernmentScheme, user_id: uuid.UUID
    ) -> None:
        if not await self.repo.has_revision(scheme.id, scheme.version or 1):
            await self._save_revision(scheme, user_id)

    @staticmethod
    def _snapshot(scheme: GovernmentScheme) -> dict[str, Any]:
        return {
            "name": scheme.name,
            "description": scheme.description,
            "eligibility": scheme.eligibility,
            "benefits": scheme.benefits,
            "category": scheme.category,
            "targetGroup": scheme.target_group,
            "stateOrRegion": scheme.state_or_region,
            "officialReferenceUrl": scheme.official_reference_url,
            "verificationStatus": scheme.verification_status,
            "lastVerifiedAt": (
                scheme.last_verified_at.isoformat() if scheme.last_verified_at else None
            ),
            "effectiveDate": scheme.effective_date.isoformat() if scheme.effective_date else None,
            "eligibilityRules": scheme.eligibility_rules,
            "requiredDocuments": scheme.required_documents or [],
            "applicationGuidance": scheme.application_guidance,
            "schemeStatus": scheme.scheme_status,
            "version": scheme.version,
        }

    @staticmethod
    def _dump_rules(data: GovernmentSchemeCreate) -> dict[str, Any] | None:
        if data.eligibility_rules is None:
            return None
        return {
            key: value.model_dump(mode="json") if hasattr(value, "model_dump") else value
            for key, value in data.eligibility_rules.items()
        }

    @staticmethod
    def _dump_documents(data: GovernmentSchemeCreate) -> list[dict[str, Any]]:
        return [item.model_dump(mode="json") for item in data.required_documents]

    @staticmethod
    def _scheme_out(scheme: GovernmentScheme) -> GovernmentSchemeOut:
        return GovernmentSchemeOut(
            id=scheme.id,
            name=scheme.name,
            description=scheme.description,
            eligibility=scheme.eligibility,
            benefits=scheme.benefits,
            category=scheme.category,
            target_group=scheme.target_group,
            state_or_region=scheme.state_or_region,
            official_reference_url=scheme.official_reference_url,
            verification_status=scheme.verification_status or "UNVERIFIED",
            last_verified_at=scheme.last_verified_at,
            effective_date=scheme.effective_date,
            eligibility_rules=scheme.eligibility_rules,
            required_documents=scheme.required_documents or [],
            application_guidance=scheme.application_guidance,
            scheme_status=scheme.scheme_status or ("ACTIVE" if scheme.active_status else "INACTIVE"),
            version=scheme.version or 1,
        )

    @staticmethod
    def _resource_out(resource: GovernmentHealthResource) -> GovernmentResourceOut:
        return GovernmentResourceOut(
            id=resource.id,
            title=resource.title,
            category=resource.category,
            description=resource.description,
            official_reference_url=resource.official_reference_url,
            source_name=resource.source_name,
            last_verified_at=resource.last_verified_at,
            verification_status=resource.verification_status or "UNVERIFIED",
            active_status=resource.active_status,
        )

    @staticmethod
    def _require_admin(user: User) -> None:
        if user.role != Role.SYSTEM_ADMIN:
            raise Forbidden()


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    from math import asin, cos, pi, sin, sqrt

    radians = pi / 180
    delta_lat = (lat2 - lat1) * radians
    delta_lon = (lon2 - lon1) * radians
    a = sin(delta_lat / 2) ** 2 + cos(lat1 * radians) * cos(lat2 * radians) * sin(delta_lon / 2) ** 2
    return 12742 * asin(sqrt(a))
