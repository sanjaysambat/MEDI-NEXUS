"""MediNexus AI API v2 - Government Healthcare Service.

Business logic for government healthcare assistance schemes, public hospital discovery,
versioned revision auditing, and client-side informational eligibility evaluation.
"""

from datetime import date, datetime, timezone
import math
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.models.government import (
    GovernmentHealthResource,
    GovernmentScheme,
    GovernmentSchemeRevision,
)
from app.models.hospital import Hospital, HospitalType
from app.models.user import Role, User
from app.schemas.government import (
    EligibilityCheckRequest,
    EligibilityCheckResponse,
    GovernmentHospitalResponse,
    GovernmentResourceCreate,
    GovernmentResourceResponse,
    GovernmentSchemeCreate,
    GovernmentSchemeResponse,
    GovernmentSchemeRevisionResponse,
    GovernmentSchemeUpdate,
    SchemeVerificationUpdate,
)


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine distance in kilometers between two geographical coordinates."""
    radians = math.pi / 180
    delta_lat = (lat2 - lat1) * radians
    delta_lon = (lon2 - lon1) * radians
    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1 * radians) * math.cos(lat2 * radians) * math.sin(delta_lon / 2) ** 2
    )
    return 12742 * math.asin(math.sqrt(a))


class GovernmentService:
    """Service handling government assistance schemes, directories, and revision control."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # -----------------------------------------------------------------------
    # Helper & RBAC Methods
    # -----------------------------------------------------------------------

    @staticmethod
    def _is_admin(user: User | None) -> bool:
        if not user:
            return False
        roles = user.roles_list
        return Role.SYSTEM_ADMIN.value in roles or "SYSTEM_ADMIN" in roles

    def _require_admin(self, user: User | None) -> None:
        if not self._is_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions: Administrator role required",
            )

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
        return [
            item.model_dump(mode="json") if hasattr(item, "model_dump") else item
            for item in data.required_documents
        ]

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
    def _to_scheme_response(scheme: GovernmentScheme) -> GovernmentSchemeResponse:
        return GovernmentSchemeResponse(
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
    def _to_resource_response(resource: GovernmentHealthResource) -> GovernmentResourceResponse:
        return GovernmentResourceResponse(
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

    async def _save_revision(self, scheme: GovernmentScheme, user_id: uuid.UUID | None) -> None:
        revision = GovernmentSchemeRevision(
            scheme_id=scheme.id,
            version=scheme.version,
            effective_date=scheme.effective_date,
            snapshot=self._snapshot(scheme),
            updated_by_user_id=user_id,
        )
        self.db.add(revision)
        await self.db.flush()

    async def _ensure_current_revision(self, scheme: GovernmentScheme, user_id: uuid.UUID | None) -> None:
        stmt = select(func.count()).select_from(GovernmentSchemeRevision).where(
            GovernmentSchemeRevision.scheme_id == scheme.id,
            GovernmentSchemeRevision.version == scheme.version,
        )
        count = (await self.db.execute(stmt)).scalar_one()
        if count == 0:
            await self._save_revision(scheme, user_id)

    # -----------------------------------------------------------------------
    # Public Schemes Listing & Inspection
    # -----------------------------------------------------------------------

    async def list_schemes(
        self,
        user: User | None,
        *,
        page: int = 1,
        limit: int = 20,
        search: str | None = None,
        category: str | None = None,
        region: str | None = None,
        target_group: str | None = None,
        include_inactive: bool = False,
    ) -> tuple[list[GovernmentSchemeResponse], int]:
        """List and filter government schemes with pagination."""
        if include_inactive and not self._is_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators may inspect inactive schemes",
            )

        stmt = select(GovernmentScheme)
        if not include_inactive:
            stmt = stmt.where(
                GovernmentScheme.active_status.is_(True),
                GovernmentScheme.scheme_status == "ACTIVE",
            )
        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                GovernmentScheme.name.ilike(term)
                | GovernmentScheme.description.ilike(term)
                | GovernmentScheme.benefits.ilike(term)
            )
        if category and category.strip():
            stmt = stmt.where(GovernmentScheme.category.ilike(category.strip()))
        if region and region.strip():
            stmt = stmt.where(GovernmentScheme.state_or_region.ilike(f"%{region.strip()}%"))
        if target_group and target_group.strip():
            stmt = stmt.where(GovernmentScheme.target_group.ilike(f"%{target_group.strip()}%"))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.db.execute(count_stmt)).scalar_one()

        paginated_stmt = stmt.order_by(GovernmentScheme.name.asc()).offset((page - 1) * limit).limit(limit)
        results = (await self.db.execute(paginated_stmt)).scalars().all()

        return [self._to_scheme_response(row) for row in results], total

    async def get_scheme(self, user: User | None, scheme_id: uuid.UUID) -> GovernmentSchemeResponse:
        """Retrieve single scheme detail enforcing visibility rules."""
        scheme = await self.db.get(GovernmentScheme, scheme_id)
        if scheme is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Government health scheme not found",
            )
        if not self._is_admin(user) and (
            not scheme.active_status or scheme.scheme_status != "ACTIVE"
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Government health scheme not found",
            )
        return self._to_scheme_response(scheme)

    async def revisions(
        self, user: User | None, scheme_id: uuid.UUID
    ) -> list[GovernmentSchemeRevisionResponse]:
        """Fetch audit revision history for a scheme."""
        await self.get_scheme(user, scheme_id)
        stmt = (
            select(GovernmentSchemeRevision)
            .where(GovernmentSchemeRevision.scheme_id == scheme_id)
            .order_by(GovernmentSchemeRevision.version.desc())
        )
        revisions = (await self.db.execute(stmt)).scalars().all()
        return [
            GovernmentSchemeRevisionResponse(
                version=r.version,
                effective_date=r.effective_date,
                snapshot=r.snapshot,
                created_at=r.created_at,
            )
            for r in revisions
        ]

    async def get_categories(self) -> list[str]:
        """Retrieve distinct active scheme categories for filtering."""
        stmt = (
            select(GovernmentScheme.category)
            .where(
                GovernmentScheme.active_status.is_(True),
                GovernmentScheme.category.isnot(None),
            )
            .distinct()
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        categories = sorted({c for c in rows if c})
        if not categories:
            categories = [
                "CENTRAL_GOVERNMENT",
                "STATE_GOVERNMENT",
                "UNIVERSAL",
                "MATERNITY",
                "SENIOR_CITIZEN",
                "CRITICAL_ILLNESS",
                "DISABILITY",
            ]
        return categories

    # -----------------------------------------------------------------------
    # Non-binding Informational Eligibility Check
    # -----------------------------------------------------------------------

    async def check_eligibility(
        self,
        user: User | None,
        scheme_id: uuid.UUID,
        data: EligibilityCheckRequest,
    ) -> EligibilityCheckResponse:
        """Evaluate non-binding informational eligibility rules without storing PHI."""
        scheme = await self.db.get(GovernmentScheme, scheme_id)
        if scheme is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Government health scheme not found",
            )
        if not self._is_admin(user) and (
            not scheme.active_status or scheme.scheme_status != "ACTIVE"
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Government health scheme not found",
            )

        rules = scheme.eligibility_rules or {}
        if not rules:
            result = "RULES_NOT_CONFIGURED"
            explanations = [
                "No structured eligibility rules are configured for this scheme. Please refer to official application guidance."
            ]
        else:
            result, explanations = self._evaluate_rules(rules, data.inputs)

        # Record audit log without storing any sensitive user input answers
        audit_entry = AuditLog(
            user_id=user.id if user else None,
            action="ELIGIBILITY_CHECKED",
            entity_type="government_scheme",
            entity_id=str(scheme.id),
            log_metadata={"result": result},
        )
        self.db.add(audit_entry)
        await self.db.commit()

        return EligibilityCheckResponse(
            result=result,
            explanations=explanations,
            official_verification_required=True,
            inputs_stored=False,
        )

    @staticmethod
    def _evaluate_rules(
        rules: dict[str, Any], inputs: dict[str, Any]
    ) -> tuple[str, list[str]]:
        explanations: list[str] = []
        missing = False
        mismatch = False

        for key, rule in rules.items():
            if not isinstance(rule, dict):
                continue
            label = str(rule.get("label") or key)
            if key not in inputs:
                explanations.append(f"Provide {label} to evaluate this configured criterion.")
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
                    explanations.append(f"{label} ({value}) is below the required minimum ({rule['minimum']}).")
                    mismatch = True
                    continue
                if rule.get("maximum") is not None and value > rule["maximum"]:
                    explanations.append(f"{label} ({value}) exceeds the configured ceiling ({rule['maximum']}).")
                    mismatch = True
                    continue
            elif input_type == "boolean":
                if not isinstance(value, bool):
                    explanations.append(f"{label} must be answered yes or no.")
                    mismatch = True
                    continue
            elif input_type == "text":
                if not isinstance(value, str):
                    explanations.append(f"{label} must be entered as text.")
                    mismatch = True
                    continue

            allowed = rule.get("allowed_values")
            if allowed is not None and value not in allowed:
                explanations.append(f"{label} does not match the configured eligible values.")
                mismatch = True
                continue

            explanations.append(f"{label} matches configured scheme criteria.")

        if mismatch:
            return "NOT_MATCHED", explanations
        if missing:
            return "MORE_INFORMATION_NEEDED", explanations
        if explanations:
            return "POTENTIALLY_ELIGIBLE", explanations
        return "RULES_NOT_CONFIGURED", ["No supported structured criteria are configured."]

    # -----------------------------------------------------------------------
    # Public Government Hospitals Directory
    # -----------------------------------------------------------------------

    async def hospitals(
        self,
        *,
        page: int = 1,
        limit: int = 20,
        search: str | None = None,
        city: str | None = None,
        state_param: str | None = None,
        department_or_service: str | None = None,
        emergency: bool | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> tuple[list[GovernmentHospitalResponse], int]:
        """Discover public government hospitals using hospital_profiles."""
        stmt = select(Hospital).where(Hospital.type == HospitalType.GOVERNMENT)

        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(Hospital.name.ilike(term) | Hospital.departments.ilike(term))
        if city and city.strip():
            stmt = stmt.where(Hospital.city.ilike(f"%{city.strip()}%"))
        if state_param and state_param.strip():
            stmt = stmt.where(Hospital.state.ilike(f"%{state_param.strip()}%"))
        if department_or_service and department_or_service.strip():
            stmt = stmt.where(Hospital.departments.ilike(f"%{department_or_service.strip()}%"))
        if emergency is not None:
            stmt = stmt.where(Hospital.emergency.is_(emergency))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.db.execute(count_stmt)).scalar_one()

        rows = (await self.db.execute(stmt)).scalars().all()

        output: list[GovernmentHospitalResponse] = []
        for h in rows:
            dist = None
            if (
                latitude is not None
                and longitude is not None
                and h.latitude is not None
                and h.longitude is not None
            ):
                dist = round(_distance_km(latitude, longitude, h.latitude, h.longitude), 1)

            dept_list = [d.strip() for d in h.departments.split(",") if d.strip()] if h.departments else []
            output.append(
                GovernmentHospitalResponse(
                    id=h.id,
                    name=h.name,
                    type=h.type.value,
                    distance_km=dist,
                    emergency=h.emergency,
                    departments=dept_list,
                )
            )

        if latitude is not None and longitude is not None:
            output.sort(key=lambda item: (item.distance_km is None, item.distance_km or 0))

        start = (page - 1) * limit
        paginated_output = output[start : start + limit]
        return paginated_output, total

    # -----------------------------------------------------------------------
    # Public Government Health Resources
    # -----------------------------------------------------------------------

    async def list_resources(
        self,
        user: User | None,
        *,
        page: int = 1,
        limit: int = 20,
        category: str | None = None,
        search: str | None = None,
        include_inactive: bool = False,
    ) -> tuple[list[GovernmentResourceResponse], int]:
        """List and filter public health resources."""
        if include_inactive and not self._is_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators may inspect inactive resources",
            )

        stmt = select(GovernmentHealthResource)
        if not include_inactive:
            stmt = stmt.where(GovernmentHealthResource.active_status.is_(True))
        if category and category.strip():
            stmt = stmt.where(GovernmentHealthResource.category.ilike(category.strip()))
        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                GovernmentHealthResource.title.ilike(term)
                | GovernmentHealthResource.description.ilike(term)
            )

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await self.db.execute(count_stmt)).scalar_one()

        paginated_stmt = stmt.order_by(GovernmentHealthResource.title.asc()).offset((page - 1) * limit).limit(limit)
        results = (await self.db.execute(paginated_stmt)).scalars().all()

        return [self._to_resource_response(r) for r in results], total

    # -----------------------------------------------------------------------
    # Administrative Mutations (Role.SYSTEM_ADMIN required)
    # -----------------------------------------------------------------------

    async def create_scheme(
        self, user: User, data: GovernmentSchemeCreate
    ) -> GovernmentSchemeResponse:
        """Create new government scheme record and record baseline revision."""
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

        audit_entry = AuditLog(
            user_id=user.id,
            action="SCHEME_CREATED",
            entity_type="government_scheme",
            entity_id=str(scheme.id),
        )
        self.db.add(audit_entry)
        if scheme.verification_status == "VERIFIED":
            verify_entry = AuditLog(
                user_id=user.id,
                action="SCHEME_VERIFIED",
                entity_type="government_scheme",
                entity_id=str(scheme.id),
            )
            self.db.add(verify_entry)

        await self.db.commit()
        await self.db.refresh(scheme)
        return self._to_scheme_response(scheme)

    async def update_scheme(
        self, user: User, scheme_id: uuid.UUID, data: GovernmentSchemeUpdate
    ) -> GovernmentSchemeResponse:
        """Update existing government scheme, increment version, and record revision snapshot."""
        self._require_admin(user)
        scheme = await self.db.get(GovernmentScheme, scheme_id)
        if scheme is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Government health scheme not found",
            )

        if data.expected_version is not None and data.expected_version != scheme.version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Version conflict: scheme is at version {scheme.version}, "
                    f"expected version {data.expected_version}. Reload and try again."
                ),
            )

        await self._ensure_current_revision(scheme, user.id)

        fields = data.model_fields_set
        new_url = (
            str(data.official_reference_url)
            if "official_reference_url" in fields and data.official_reference_url
            else (None if "official_reference_url" in fields else scheme.official_reference_url)
        )
        merged_verification = (
            data.verification_status
            if "verification_status" in fields and data.verification_status is not None
            else scheme.verification_status
        )
        merged_verified_at = (
            data.last_verified_at if "last_verified_at" in fields else scheme.last_verified_at
        )
        if merged_verification == "VERIFIED" and (not new_url or merged_verified_at is None):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="A source URL and verification date are required to mark a scheme verified",
            )

        source_changed = scheme.official_reference_url != new_url
        verification_changed = (
            scheme.verification_status != "VERIFIED" and merged_verification == "VERIFIED"
        )

        if "name" in fields and data.name is not None:
            scheme.name = data.name
        if "description" in fields:
            scheme.description = data.description
        if "eligibility" in fields:
            scheme.eligibility = data.eligibility
        if "benefits" in fields:
            scheme.benefits = data.benefits
        if "category" in fields:
            scheme.category = data.category
        if "target_group" in fields:
            scheme.target_group = data.target_group
        if "state_or_region" in fields:
            scheme.state_or_region = data.state_or_region
        if "official_reference_url" in fields:
            scheme.official_reference_url = new_url
        if "verification_status" in fields and data.verification_status is not None:
            scheme.verification_status = data.verification_status
        if "last_verified_at" in fields:
            scheme.last_verified_at = data.last_verified_at
        if "effective_date" in fields:
            scheme.effective_date = data.effective_date
        if "eligibility_rules" in fields:
            scheme.eligibility_rules = self._dump_rules(data)
        if "required_documents" in fields and data.required_documents is not None:
            scheme.required_documents = self._dump_documents(data)
        if "application_guidance" in fields:
            scheme.application_guidance = data.application_guidance
        if "scheme_status" in fields and data.scheme_status is not None:
            scheme.scheme_status = data.scheme_status
            scheme.active_status = data.scheme_status == "ACTIVE"
        if "scheme_metadata" in fields:
            scheme.scheme_metadata = data.scheme_metadata
        scheme.updated_by_user_id = user.id
        scheme.version += 1

        await self.db.flush()
        await self._save_revision(scheme, user.id)

        action = "SCHEME_VERIFIED" if verification_changed else ("SCHEME_SOURCE_UPDATED" if source_changed else "SCHEME_UPDATED")
        audit_entry = AuditLog(
            user_id=user.id,
            action=action,
            entity_type="government_scheme",
            entity_id=str(scheme.id),
        )
        self.db.add(audit_entry)
        await self.db.commit()
        await self.db.refresh(scheme)
        return self._to_scheme_response(scheme)

    async def update_verification(
        self,
        user: User,
        scheme_id: uuid.UUID,
        data: SchemeVerificationUpdate,
    ) -> GovernmentSchemeResponse:
        """Update scheme verification evidence and log audit record."""
        self._require_admin(user)
        scheme = await self.db.get(GovernmentScheme, scheme_id)
        if scheme is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Government health scheme not found",
            )
        if data.verification_status == "VERIFIED" and (
            scheme.official_reference_url is None or data.last_verified_at is None
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="A source URL and verification date are required to mark a scheme verified",
            )

        await self._ensure_current_revision(scheme, user.id)
        scheme.verification_status = data.verification_status
        scheme.last_verified_at = data.last_verified_at
        scheme.updated_by_user_id = user.id
        scheme.version += 1

        await self.db.flush()
        await self._save_revision(scheme, user.id)

        action = "SCHEME_VERIFIED" if data.verification_status == "VERIFIED" else "SCHEME_SOURCE_UPDATED"
        audit_entry = AuditLog(
            user_id=user.id,
            action=action,
            entity_type="government_scheme",
            entity_id=str(scheme.id),
            log_metadata={"verification_status": scheme.verification_status},
        )
        self.db.add(audit_entry)
        await self.db.commit()
        await self.db.refresh(scheme)
        return self._to_scheme_response(scheme)

    async def create_resource(
        self, user: User, data: GovernmentResourceCreate
    ) -> GovernmentResourceResponse:
        """Create government health resource."""
        self._require_admin(user)
        resource = GovernmentHealthResource(
            title=data.title,
            category=data.category,
            description=data.description,
            official_reference_url=str(data.official_reference_url) if data.official_reference_url else None,
            source_name=data.source_name,
            last_verified_at=data.last_verified_at,
            verification_status=data.verification_status,
            active_status=data.active_status,
            updated_by_user_id=user.id,
        )
        self.db.add(resource)
        await self.db.flush()

        audit_entry = AuditLog(
            user_id=user.id,
            action="GOVERNMENT_RESOURCE_CREATED",
            entity_type="government_health_resource",
            entity_id=str(resource.id),
        )
        self.db.add(audit_entry)
        await self.db.commit()
        await self.db.refresh(resource)
        return self._to_resource_response(resource)

    async def update_resource(
        self, user: User, resource_id: uuid.UUID, data: GovernmentResourceCreate
    ) -> GovernmentResourceResponse:
        """Update government health resource."""
        self._require_admin(user)
        resource = await self.db.get(GovernmentHealthResource, resource_id)
        if resource is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Government health resource not found",
            )
        resource.title = data.title
        resource.category = data.category
        resource.description = data.description
        resource.official_reference_url = str(data.official_reference_url) if data.official_reference_url else None
        resource.source_name = data.source_name
        resource.last_verified_at = data.last_verified_at
        resource.verification_status = data.verification_status
        resource.active_status = data.active_status
        resource.updated_by_user_id = user.id

        audit_entry = AuditLog(
            user_id=user.id,
            action="GOVERNMENT_RESOURCE_UPDATED",
            entity_type="government_health_resource",
            entity_id=str(resource.id),
        )
        self.db.add(audit_entry)
        await self.db.commit()
        await self.db.refresh(resource)
        return self._to_resource_response(resource)

    # -----------------------------------------------------------------------
    # Verified Authentic Baseline Seeding
    # -----------------------------------------------------------------------

    async def seed_verified_data(self) -> dict[str, int]:
        """Populate database with authentic verified official schemes and health resources."""
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        schemes_seeded = 0
        resources_seeded = 0

        for item in VERIFIED_GOVERNMENT_SCHEMES:
            stmt = select(GovernmentScheme).where(GovernmentScheme.name == item["name"])
            existing = (await self.db.execute(stmt)).scalar_one_or_none()
            if existing is None:
                scheme = GovernmentScheme(
                    name=item["name"],
                    description=item["description"],
                    eligibility=item["eligibility"],
                    benefits=item["benefits"],
                    category=item["category"],
                    target_group=item["target_group"],
                    state_or_region=item["state_or_region"],
                    official_reference_url=item["official_reference_url"],
                    verification_status=item["verification_status"],
                    last_verified_at=now,
                    effective_date=item["effective_date"],
                    eligibility_rules=item["eligibility_rules"],
                    required_documents=item["required_documents"],
                    application_guidance=item["application_guidance"],
                    active_status=True,
                    scheme_status="ACTIVE",
                    version=1,
                )
                self.db.add(scheme)
                await self.db.flush()
                await self._save_revision(scheme, None)
                schemes_seeded += 1

        for r_item in VERIFIED_GOVERNMENT_RESOURCES:
            stmt = select(GovernmentHealthResource).where(GovernmentHealthResource.title == r_item["title"])
            existing = (await self.db.execute(stmt)).scalar_one_or_none()
            if existing is None:
                res = GovernmentHealthResource(
                    title=r_item["title"],
                    category=r_item["category"],
                    description=r_item["description"],
                    official_reference_url=r_item["official_reference_url"],
                    source_name=r_item["source_name"],
                    last_verified_at=now,
                    verification_status=r_item["verification_status"],
                    active_status=r_item["active_status"],
                )
                self.db.add(res)
                resources_seeded += 1

        await self.db.commit()
        return {"schemes_seeded": schemes_seeded, "resources_seeded": resources_seeded}


VERIFIED_GOVERNMENT_SCHEMES = [
    {
        "name": "Ayushman Bharat Pradhan Mantri Jan Arogya Yojana (AB PM-JAY)",
        "category": "CENTRAL_GOVERNMENT",
        "state_or_region": "National",
        "official_reference_url": "https://pmjay.gov.in/",
        "description": (
            "Centrally sponsored national health protection scheme providing ₹5,00,000 health cover per family per year "
            "for secondary and tertiary care hospitalization across empaneled public and private hospitals. Expanded in Sept 2024 "
            "under Union Cabinet decision (PIB PRID 2053890) to cover all senior citizens aged 70 and above with a dedicated additional "
            "top-up of ₹5,00,000 per year via Ayushman Vay Vandana Card."
        ),
        "eligibility": (
            "1. Families identified under deprivation criteria of Socio-Economic Caste Census (SECC 2011) and active PM-JAY registry.\n"
            "2. All senior citizens aged 70 years and above, irrespective of income/socio-economic status (Ayushman Vay Vandana Card).\n"
            "3. Senior citizens in already covered families receive an exclusive ₹5L top-up; uncovered senior households receive ₹5L floater."
        ),
        "benefits": (
            "₹5,00,000 per family per year on a cashless, paperless basis covering 1,949 treatment procedures (HBP 2022). "
            "Includes pre-hospitalization (3 days) and post-hospitalization (15 days) diagnostics and medicines. "
            "Excludes cosmetic, fertility, routine outpatient OPD, and unapproved experimental care."
        ),
        "target_group": "Bottom 40% vulnerable population and all universal citizens aged 70+",
        "verification_status": "VERIFIED",
        "effective_date": date(2024, 9, 11),
        "eligibility_rules": {
            "incomeCeilingAnnual": None,
            "universalSeniorCitizenAge": 70,
            "requiresRiceRationCard": False,
            "requiresAadhaar": True,
            "excludesPureOPD": True,
            "excludesCosmeticSurgery": True,
            "excludesFertilityProcedures": True,
            "pibReleaseId": "2053890",
            "statutoryGuideline": "NHA HBP 2022",
        },
        "required_documents": [
            {"name": "Aadhaar Card", "officially_required": True, "source_reference": "https://pmjay.gov.in/"},
            {"name": "Ration Card / PM-JAY Family ID", "officially_required": False, "source_reference": None},
            {"name": "Ayushman Vay Vandana Card", "officially_required": True, "source_reference": "https://beneficiary.nha.gov.in/"},
        ],
        "application_guidance": (
            "Apply online via beneficiary.nha.gov.in or through Ayushman Mitra helpdesks at any empaneled hospital. "
            "Citizens aged 70+ can self-enroll on the Ayushman App using Aadhaar e-KYC."
        ),
    },
    {
        "name": "Chief Minister's Comprehensive Health Insurance Scheme (TN CMCHIS)",
        "category": "STATE_GOVERNMENT",
        "state_or_region": "Tamil Nadu",
        "official_reference_url": "https://www.cmchistn.com/",
        "description": (
            "Flagship healthcare assurance scheme of the Government of Tamil Nadu administered by the Department of Health "
            "and Family Welfare and United India Insurance Company. Converged with AB PM-JAY to provide cashless hospital "
            "treatment up to ₹5,00,000 per family per year across over 1,090 approved procedures."
        ),
        "eligibility": (
            "1. Resident families of Tamil Nadu whose annual household income is less than ₹1,20,000 per annum "
            "(revised upwards under G.O. (Ms) No. 560, Health and Family Welfare Department, dated 16.12.2021).\n"
            "2. Holding a valid Smart Rice Family Ration Card.\n"
            "3. Enrolled Sri Lankan Tamil refugees residing in designated camps are eligible without income ceiling."
        ),
        "benefits": (
            "Cashless coverage up to ₹5,00,000 per family per year on floater basis. Covers 1,090 medical/surgical procedures, "
            "8 diagnostic packages, and 52 follow-up therapies. Excludes pure OPD, elective cosmetic procedures, and unapproved private clinics. "
            "Dedicated 24/7 Toll-Free Helpline: 1800 425 3993."
        ),
        "target_group": "Low-income resident families of Tamil Nadu (annual income < ₹1,20,000)",
        "verification_status": "VERIFIED",
        "effective_date": date(2021, 12, 16),
        "eligibility_rules": {
            "incomeCeilingAnnual": 120000,
            "requiresSmartRiceRationCard": True,
            "requiresAadhaar": True,
            "applicableState": "Tamil Nadu",
            "statutoryGovernmentOrder": "G.O. (Ms) No. 560 dated 16.12.2021",
            "helpline": "1800 425 3993",
        },
        "required_documents": [
            {"name": "Smart Rice Family Ration Card", "officially_required": True, "source_reference": "https://www.cmchistn.com/"},
            {"name": "Income Certificate from VAO / Revenue Authority", "officially_required": True, "source_reference": "https://www.cmchistn.com/"},
            {"name": "Aadhaar Card", "officially_required": True, "source_reference": "https://uidai.gov.in/"},
        ],
        "application_guidance": (
            "Submit Smart Ration Card, Income Certificate, and Aadhaar cards of family members to the District Kiosk at the District Collectorate "
            "or contact the CMCHIS Help Desk at any District Headquarter Hospital."
        ),
    },
]

VERIFIED_GOVERNMENT_RESOURCES = [
    {
        "title": "National Health Helpline (1075 Toll Free)",
        "category": "HELPLINE",
        "description": "24x7 toll-free public health assistance, immunization information, and health scheme advisory run by the Ministry of Health and Family Welfare (MoHFW).",
        "official_reference_url": "https://www.mohfw.gov.in/",
        "source_name": "Ministry of Health and Family Welfare, Government of India",
        "verification_status": "VERIFIED",
        "active_status": True,
    },
    {
        "title": "PM-JAY Beneficiary Portal",
        "category": "PORTAL",
        "description": "Official citizen portal to check eligibility for AB PM-JAY, generate Ayushman Cards, and locate empaneled hospitals across India.",
        "official_reference_url": "https://beneficiary.nha.gov.in/",
        "source_name": "National Health Authority (NHA)",
        "verification_status": "VERIFIED",
        "active_status": True,
    },
    {
        "title": "Tele-MANAS Mental Health Helpline (14416)",
        "category": "HELPLINE",
        "description": "Comprehensive 24/7 tele-mental health counseling service established by the Government of India with toll-free access across 20+ regional languages.",
        "official_reference_url": "https://telemanas.mohfw.gov.in/",
        "source_name": "Ministry of Health and Family Welfare, Government of India",
        "verification_status": "VERIFIED",
        "active_status": True,
    },
]

