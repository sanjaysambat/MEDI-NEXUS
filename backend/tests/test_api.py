from datetime import UTC, datetime, timedelta

from tests.conftest import auth, signup


def next_weekday_10am() -> str:
    d = datetime.now(UTC).replace(hour=10, minute=0, second=0, microsecond=0) + timedelta(days=2)
    while d.weekday() > 4:
        d += timedelta(days=1)
    return d.isoformat()


async def test_health(client):
    health = await client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "service": "MediNexus AI API"}

    live = await client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = await client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ok"

    result = await client.get("/health/db")
    assert result.status_code == 200
    assert result.json() == {"status": "ok", "database": "connected"}

    api_db = await client.get("/api/health/database")
    assert api_db.status_code == 200
    assert api_db.json() == {"status": "ok", "database": "connected"}


async def test_register_login_me(client):
    tok = await signup(client, "p@example.com")
    r = await client.get("/api/v1/patients/me", headers=auth(tok))
    assert r.status_code == 200 and r.json()["data"]["email"] == "p@example.com"


async def test_cannot_self_register_admin(client):
    r = await client.post("/api/v1/auth/register", json={"fullName": "Eve Admin", "email": "e@example.com", "password": "StrongPass123!", "role": "SYSTEM_ADMIN"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_requires_auth_and_role(client):
    assert (await client.get("/api/v1/patients/me")).status_code == 401
    tok = await signup(client, "p@example.com")
    r = await client.post("/api/v1/hospitals", json={"name": "X Hospital", "type": "PRIVATE"}, headers=auth(tok))
    assert r.status_code == 403


async def test_lockout_after_failed_logins(client):
    await signup(client, "p@example.com")
    for _ in range(5):
        await client.post("/api/v1/auth/login", json={"email": "p@example.com", "password": "wrong-password"})
    r = await client.post("/api/v1/auth/login", json={"email": "p@example.com", "password": "StrongPass123!"})
    assert r.status_code == 423


async def test_refresh_rotation_blocks_reuse(client):
    tok = await signup(client, "p@example.com")
    r1 = await client.post("/api/v1/auth/refresh", json={"refreshToken": tok["refreshToken"]})
    assert r1.status_code == 200
    r2 = await client.post("/api/v1/auth/refresh", json={"refreshToken": tok["refreshToken"]})
    assert r2.status_code == 401


async def test_booking_and_double_booking(client, verified_doctor):
    a, b = await signup(client, "a@example.com"), await signup(client, "b@example.com")
    body = {"doctorId": verified_doctor, "startTime": next_weekday_10am()}
    assert (await client.post("/api/v1/appointments", json=body, headers=auth(a))).status_code == 201
    r = await client.post("/api/v1/appointments", json=body, headers=auth(b))
    assert r.status_code == 409 and r.json()["error"]["code"] == "SLOT_TAKEN"


async def test_invalid_slot_rejected(client, verified_doctor):
    a = await signup(client, "a@example.com")
    t = (datetime.fromisoformat(next_weekday_10am()).replace(hour=3)).isoformat()
    r = await client.post("/api/v1/appointments", json={"doctorId": verified_doctor, "startTime": t}, headers=auth(a))
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_SLOT"


async def test_other_patient_cannot_see_or_cancel(client, verified_doctor):
    a, b = await signup(client, "a@example.com"), await signup(client, "b@example.com")
    appt = (await client.post("/api/v1/appointments", json={"doctorId": verified_doctor, "startTime": next_weekday_10am()}, headers=auth(a))).json()["data"]
    assert (await client.get(f"/api/v1/appointments/{appt['id']}", headers=auth(b))).status_code == 404
    assert (await client.delete(f"/api/v1/appointments/{appt['id']}", headers=auth(b))).status_code == 404
    assert (await client.delete(f"/api/v1/appointments/{appt['id']}", headers=auth(a))).status_code == 200
    assert (await client.delete(f"/api/v1/appointments/{appt['id']}", headers=auth(a))).status_code == 409


async def test_doctor_cannot_self_verify(client):
    tok = await signup(client, "doc@example.com", "DOCTOR")
    r = await client.put("/api/v1/doctors/profile", json={"specialty": "Cardiology", "registrationNumber": "REG1", "verification": "VERIFIED"}, headers=auth(tok))
    assert r.json()["data"]["verification"] == "PENDING"
