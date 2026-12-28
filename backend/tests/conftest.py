import os

os.environ.update(DATABASE_URL="sqlite+aiosqlite:///./test.db", JWT_SECRET="x" * 40, JWT_REFRESH_SECRET="y" * 40)

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, DoctorProfile  # noqa: E402
from app.models.profiles import Verification  # noqa: E402


@pytest.fixture(autouse=True)
async def db():
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def signup(client, email, role="PATIENT", name="Test User"):
    r = await client.post("/api/v1/auth/register", json={"fullName": name, "email": email, "password": "StrongPass123!", "role": role})
    assert r.status_code == 201, r.text
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass123!"})
    return r.json()["data"]


def auth(tok):
    return {"Authorization": f"Bearer {tok['accessToken']}"}


@pytest.fixture
async def verified_doctor(client):
    tok = await signup(client, "doc@example.com", "DOCTOR", "Dr Test")
    async with SessionLocal() as s:
        d = (await s.execute(select(DoctorProfile))).scalar_one()
        d.verification, d.specialty = Verification.VERIFIED, "Cardiology"
        await s.commit()
        return str(d.id)
