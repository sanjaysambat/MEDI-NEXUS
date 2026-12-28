"""MediNexus AI API v2 - Test Fixtures and Configuration.

Configures an isolated SQLite async test database so tests never touch
the production or staging PostgreSQL databases.
"""

from collections.abc import AsyncGenerator
import uuid

from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.patient import PatientProfile
from app.models.user import Role, User

# In-memory async SQLite engine with StaticPool for test session isolation
test_engine = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


@pytest.fixture(autouse=True)
def isolate_medical_vault_storage(tmp_path, monkeypatch):
    """Redirect vault file storage into pytest tmp_path so live backend/storage stays clean."""
    vault_dir = tmp_path / "medical_vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    monkeypatch.setattr(settings, "MEDICAL_DOCUMENT_STORAGE_PATH", str(vault_dir))
    return vault_dir


@pytest.fixture(autouse=True)
async def initialize_test_database():
    """Create fresh schema before each test and drop it afterwards."""
    rate_limiter.reset()
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a test database session."""
    async with TestingSessionLocal() as session:
        yield session


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an AsyncClient wired with the overridden test database session."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with TestingSessionLocal() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
async def seed_patient(db_session: AsyncSession) -> dict:
    """Create an active patient user in the test database."""
    password = "PatientPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="patient@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Sarah Connor",
        phone="+15551234567",
        role=Role.PATIENT,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_patient_two(db_session: AsyncSession) -> dict:
    """Create a second active patient user in the test database for IDOR testing."""
    password = "PatientTwoPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="patient2@medinexus.org",
        hashed_password=hash_password(password),
        full_name="John Connor",
        phone="+15551234568",
        role=Role.PATIENT,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_doctor(db_session: AsyncSession) -> dict:
    """Create a verified active doctor user in the test database."""
    password = "DoctorPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="doctor@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Dr. Gregory House",
        phone="+15559876543",
        role=Role.DOCTOR,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_doctor_two(db_session: AsyncSession) -> dict:
    """Create a second active doctor user in the test database for IDOR testing."""
    password = "DoctorTwoPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="doctor2@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Dr. James Wilson",
        phone="+15559876544",
        role=Role.DOCTOR,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_admin(db_session: AsyncSession) -> dict:
    """Create a system admin user in the test database."""
    password = "AdminPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="admin@medinexus.org",
        hashed_password=hash_password(password),
        full_name="System Administrator",
        phone="+15550001111",
        role=Role.SYSTEM_ADMIN,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_inactive_user(db_session: AsyncSession) -> dict:
    """Create an inactive user in the test database."""
    password = "InactivePassword123!"
    user = User(
        id=uuid.uuid4(),
        email="inactive@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Inactive User",
        role=Role.PATIENT,
        is_active=False,
        email_verified=False,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
    }


@pytest.fixture
async def seed_pharmacy_admin(db_session: AsyncSession) -> dict:
    """Create a pharmacy admin user in the test database."""
    password = "PharmacyAdminPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="pharmacist@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Chief Pharmacist",
        phone="+15559998888",
        role=Role.PHARMACY_ADMIN,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_lab_admin(db_session: AsyncSession) -> dict:
    """Create a laboratory admin user in the test database."""
    password = "LabAdminPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="labadmin@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Chief Lab Director",
        phone="+15557776666",
        role=Role.LAB_ADMIN,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_lab_admin_two(db_session: AsyncSession) -> dict:
    """Create a second laboratory admin user in the test database for IDOR testing."""
    password = "LabAdminTwoPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="labadmin2@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Secondary Lab Director",
        phone="+15557776667",
        role=Role.LAB_ADMIN,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_insurance_agent(db_session: AsyncSession) -> dict:
    """Create a verified active insurance agent user in the test database."""
    password = "InsuranceAgentPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="agent@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Agent Arthur Pendelton",
        phone="+15554443333",
        role=Role.INSURANCE_AGENT,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_insurance_agent_two(db_session: AsyncSession) -> dict:
    """Create a second insurance agent user for IDOR testing."""
    password = "InsuranceAgentTwoPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="agent2@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Agent Beatrice Callow",
        phone="+15554443334",
        role=Role.INSURANCE_AGENT,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }


@pytest.fixture
async def seed_hospital_admin(db_session: AsyncSession) -> dict:
    """Create a hospital administrator user in the test database."""
    password = "HospitalAdminPassword123!"
    user = User(
        id=uuid.uuid4(),
        email="hospadmin@medinexus.org",
        hashed_password=hash_password(password),
        full_name="Hospital Director Vance",
        phone="+15558887777",
        role=Role.HOSPITAL_ADMIN,
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return {
        "user": user,
        "email": user.email,
        "password": password,
        "id": user.id,
        "role": user.role,
    }
