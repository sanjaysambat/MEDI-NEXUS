"""Idempotent Staging/Development Unified QA Account Provisioning Script.

Provisions or rotates credentials and workspace-supporting profiles for a single
staging QA email strictly from environment variables (zero hardcoded secrets).
Never modifies PostgreSQL schema or bypasses Alembic revision governance.

Required environment variables:
  QA_UNIFIED_EMAIL     Existing or target QA email address (lowercase-normalized)
  QA_UNIFIED_PASSWORD  Strong plaintext password rotated via env var only

Optional environment variables:
  QA_UNIFIED_FULL_NAME Display name if creating a new row (default: "Platform QA Admin")
"""

import asyncio
import os
from pathlib import Path
import sys
import uuid

API_V2_ROOT = Path(__file__).resolve().parent.parent
if str(API_V2_ROOT) not in sys.path:
    sys.path.insert(0, str(API_V2_ROOT))

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import get_settings
from app.core.security import hash_password, validate_password_strength
from app.db.session import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.patient import PatientProfile
from app.models.user import Role, RoleCatalog, User, UserRoleAssociation


async def provision_unified_qa_user() -> None:
    """Idempotently provision the unified QA user and supporting workspace profiles."""
    settings = get_settings()
    if not settings.is_qa_staging_environment:
        raise RuntimeError(
            f"Refusing to run QA unified provisioning in ENVIRONMENT={settings.ENVIRONMENT!r}. "
            "Only allowed in development/staging/local environments."
        )

    raw_email = (os.getenv("QA_UNIFIED_EMAIL") or "").strip().lower()
    raw_password = os.getenv("QA_UNIFIED_PASSWORD") or ""
    full_name_default = (os.getenv("QA_UNIFIED_FULL_NAME") or "MediNexus QA Admin").strip()

    if not raw_email or "@" not in raw_email:
        raise RuntimeError("QA_UNIFIED_EMAIL environment variable is required and must be a valid email.")
    validate_password_strength(raw_password)

    hashed = hash_password(raw_password)

    async with AsyncSessionLocal() as db:
        # 1. Prevent duplicate account creation (case-insensitive match)
        stmt = select(User).where(func.lower(User.email) == raw_email, User.deleted_at.is_(None))
        result = await db.execute(stmt)
        existing_rows = result.scalars().all()
        if len(existing_rows) > 1:
            raise RuntimeError(f"Duplicate active user rows detected for {raw_email}; aborting cleanly.")

        user = existing_rows[0] if existing_rows else None
        created_new = False

        if user is None:
            user = User(
                email=raw_email,
                hashed_password=hashed,
                full_name=full_name_default,
                role=Role.SYSTEM_ADMIN,
                is_active=True,
                email_verified=True,
                failed_logins=0,
                locked_until=None,
            )
            db.add(user)
            await db.flush()
            created_new = True
        else:
            # Preserve existing user UUID & non-auth data; rotate hash and reset lockouts
            user.email = raw_email
            user.hashed_password = hashed
            user.role = Role.SYSTEM_ADMIN
            user.is_active = True
            user.email_verified = True
            user.failed_logins = 0
            user.locked_until = None
            await db.flush()

        # 2. Ensure canonical DB role catalog rows exist (zero schema modification)
        for canonical_role in Role:
            stmt_role = (
                pg_insert(RoleCatalog)
                .values(
                    id=uuid.uuid4(),
                    name=canonical_role,
                    description=f"Canonical {canonical_role.value} role",
                )
                .on_conflict_do_nothing(index_elements=["name"])
            )
            await db.execute(stmt_role)

        # Ensure explicit user_roles link for SYSTEM_ADMIN exists idempotently
        sys_role_row = (
            await db.execute(select(RoleCatalog).where(RoleCatalog.name == Role.SYSTEM_ADMIN))
        ).scalar_one_or_none()
        if sys_role_row is not None:
            existing_assoc = (
                await db.execute(
                    select(UserRoleAssociation).where(
                        UserRoleAssociation.user_id == user.id,
                        UserRoleAssociation.role_id == sys_role_row.id,
                    )
                )
            ).scalar_one_or_none()
            if existing_assoc is None:
                db.add(UserRoleAssociation(user_id=user.id, role_id=sys_role_row.id))

        # 3. Ensure a primary HospitalProfile exists so Hospital Admin / HR / Doctor workspaces have context
        hospital = (
            await db.execute(select(Hospital).where(Hospital.admin_user_id == user.id))
        ).scalar_one_or_none()
        if hospital is None:
            hospital = (await db.execute(select(Hospital).limit(1))).scalar_one_or_none()
            if hospital is None:
                hospital = Hospital(
                    name="MediNexus Central Staging Hospital",
                    type=HospitalType.PRIVATE,
                    address="100 Healthcare Innovation Blvd",
                    city="Bengaluru",
                    state="Karnataka",
                    emergency=True,
                    departments="Cardiology,General Medicine,Emergency,Radiology,Laboratory",
                    admin_user_id=user.id,
                    verification="VERIFIED",
                    ambulance_available=True,
                )
                db.add(hospital)
                await db.flush()
            elif hospital.admin_user_id is None:
                hospital.admin_user_id = user.id

        # 4. Ensure PatientProfile exists (preserving existing row if present)
        patient_profile = (
            await db.execute(select(PatientProfile).where(PatientProfile.user_id == user.id))
        ).scalar_one_or_none()
        if patient_profile is None:
            patient_profile = PatientProfile(user_id=user.id)
            db.add(patient_profile)
            await db.flush()

        # 5. Ensure DoctorProfile exists for Doctor / Telemedicine / Schedule workspace routes
        doctor_profile = (
            await db.execute(select(DoctorProfile).where(DoctorProfile.user_id == user.id))
        ).scalar_one_or_none()
        if doctor_profile is None:
            doctor_profile = DoctorProfile(
                user_id=user.id,
                hospital_id=hospital.id,
                specialty="Internal Medicine",
                qualification="MD, General Medicine",
                experience_years=8,
                verification=VerificationStatus.VERIFIED,
                consultation_modes="In-person,Telemedicine",
            )
            db.add(doctor_profile)
            await db.flush()

        # 6. Write non-PHI AuditLog event
        db.add(
            AuditLog(
                user_id=user.id,
                action="QA_UNIFIED_ACCOUNT_PROVISIONED",
                entity_type="user",
                entity_id=str(user.id),
                log_metadata={
                    "created_new": created_new,
                    "role": user.role.value,
                    "environment": settings.ENVIRONMENT,
                    "has_patient_profile": True,
                    "has_doctor_profile": True,
                    "hospital_id": str(hospital.id),
                },
            )
        )

        await db.commit()

    print(
        f"PROVISION_OK user_id={user.id} role={user.role.value} "
        f"created_new={created_new} patient_profile=True doctor_profile=True"
    )


if __name__ == "__main__":
    asyncio.run(provision_unified_qa_user())
