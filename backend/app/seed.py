import asyncio

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal
from app.models.hospital_ext import HospitalDepartment
from app.models.profiles import (
    DoctorProfile,
    Hospital,
    HospitalType,
    PatientProfile,
    Verification,
)
from app.models.user import Role, RoleCatalog, User, UserRoleAssociation


async def ensure_role(session: AsyncSession, role: Role) -> RoleCatalog:
    result = await session.execute(select(RoleCatalog).where(RoleCatalog.name == role))
    catalog_role = result.scalar_one_or_none()
    if catalog_role is None:
        catalog_role = RoleCatalog(name=role, description=role.value.replace("_", " ").title())
        session.add(catalog_role)
        await session.flush()
    return catalog_role


async def ensure_user(session: AsyncSession, email: str, full_name: str, role: Role, password: str, phone: str | None = None) -> User:
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(
            email=email,
            full_name=full_name,
            hashed_password=PasswordHasher().hash(password),
            phone=phone,
            role=role,
            is_active=True,
            email_verified=True,
        )
        session.add(user)
        await session.flush()
    else:
        user.full_name = full_name
        user.phone = phone
        user.role = role
        user.is_active = True
        user.email_verified = True
    return user


async def seed_demo_data() -> None:
    async with SessionLocal() as session:
        async with session.begin():
            for role in Role:
                await ensure_role(session, role)

            admin_user = await ensure_user(
                session,
                email="admin@medinexus.demo",
                full_name="System Administrator",
                role=Role.SYSTEM_ADMIN,
                password="DemoAdmin123!",
                phone="+15550199",
            )
            admin_role = await ensure_role(session, Role.SYSTEM_ADMIN)
            assignment = await session.execute(
                select(UserRoleAssociation).where(
                    UserRoleAssociation.user_id == admin_user.id,
                    UserRoleAssociation.role_id == admin_role.id,
                )
            )
            if assignment.scalar_one_or_none() is None:
                session.add(UserRoleAssociation(user_id=admin_user.id, role_id=admin_role.id))

            doctor_user = await ensure_user(
                session,
                email="doctor@medinexus.demo",
                full_name="Dr. Jane Smith",
                role=Role.DOCTOR,
                password="DemoDoctor123!",
                phone="+15550198",
            )
            doctor_role = await ensure_role(session, Role.DOCTOR)
            doctor_assignment = await session.execute(
                select(UserRoleAssociation).where(
                    UserRoleAssociation.user_id == doctor_user.id,
                    UserRoleAssociation.role_id == doctor_role.id,
                )
            )
            if doctor_assignment.scalar_one_or_none() is None:
                session.add(UserRoleAssociation(user_id=doctor_user.id, role_id=doctor_role.id))

            patient_user = await ensure_user(
                session,
                email="patient@medinexus.demo",
                full_name="Demo Patient",
                role=Role.PATIENT,
                password="DemoPatient123!",
                phone="+15550197",
            )
            patient_role = await ensure_role(session, Role.PATIENT)
            patient_assignment = await session.execute(
                select(UserRoleAssociation).where(
                    UserRoleAssociation.user_id == patient_user.id,
                    UserRoleAssociation.role_id == patient_role.id,
                )
            )
            if patient_assignment.scalar_one_or_none() is None:
                session.add(UserRoleAssociation(user_id=patient_user.id, role_id=patient_role.id))

            hospital = await session.execute(select(Hospital).where(Hospital.name == "MediNexus Demo Hospital"))
            hospital = hospital.scalar_one_or_none()
            if hospital is None:
                hospital = Hospital(
                    name="MediNexus Demo Hospital",
                    type=HospitalType.PRIVATE,
                    address="123 Demo Street",
                    city="Seattle",
                    state="WA",
                    postal_code="98101",
                    email="hello@medinexus.demo",
                    phone="+15550196",
                    emergency=True,
                    verification=Verification.VERIFIED,
                )
                session.add(hospital)
                await session.flush()

            department = await session.execute(select(HospitalDepartment).where(HospitalDepartment.hospital_id == hospital.id, HospitalDepartment.name == "Cardiology"))
            department = department.scalar_one_or_none()
            if department is None:
                department = HospitalDepartment(name="Cardiology", description="Demo cardiology department", hospital_id=hospital.id)
                session.add(department)
                await session.flush()

            doctor_record = await session.execute(select(DoctorProfile).where(DoctorProfile.user_id == doctor_user.id))
            doctor_record = doctor_record.scalar_one_or_none()
            if doctor_record is None:
                doctor_record = DoctorProfile(
                    user_id=doctor_user.id,
                    hospital_id=hospital.id,
                    registration_number="MD-DEMO-1001",
                    specialty="Cardiology",
                    verification=Verification.VERIFIED,
                )
                session.add(doctor_record)
                await session.flush()

            patient_record = await session.execute(select(PatientProfile).where(PatientProfile.user_id == patient_user.id))
            patient_record = patient_record.scalar_one_or_none()
            if patient_record is None:
                patient_record = PatientProfile(
                    user_id=patient_user.id,
                    date_of_birth=None,
                    gender="F",
                    blood_group="O+",
                    address="456 Demo Avenue",
                    city="Seattle",
                    state="WA",
                    country="USA",
                )
                session.add(patient_record)


if __name__ == "__main__":
    asyncio.run(seed_demo_data())
