import uuid
import pytest
from tests.conftest import auth, signup


@pytest.fixture
async def doctor_token(client):
    return await signup(client, "dr.schedule.test@medinexus.health", role="DOCTOR", name="Dr. Schedule Tester")


@pytest.fixture
async def patient_token(client):
    return await signup(client, "patient.schedule.test@medinexus.health", role="PATIENT", name="Patient Tester")


async def test_unauthenticated_schedule_access(client):
    r1 = await client.get("/api/v1/schedule")
    assert r1.status_code == 401

    r2 = await client.put("/api/v1/schedule", json=[])
    assert r2.status_code == 401

    r3 = await client.get("/api/v1/schedule/exceptions")
    assert r3.status_code == 401

    r4 = await client.post("/api/v1/schedule/exceptions", json={"exceptionDate": "2026-11-01"})
    assert r4.status_code == 401


async def test_patient_forbidden_schedule_access(client, patient_token):
    headers = auth(patient_token)

    r1 = await client.get("/api/v1/schedule", headers=headers)
    assert r1.status_code == 403

    r2 = await client.put("/api/v1/schedule", json=[], headers=headers)
    assert r2.status_code == 403

    r3 = await client.get("/api/v1/schedule/exceptions", headers=headers)
    assert r3.status_code == 403

    r4 = await client.post(
        "/api/v1/schedule/exceptions",
        json={"exceptionDate": "2026-11-01", "reason": "Test", "exceptionType": "leave"},
        headers=headers,
    )
    assert r4.status_code == 403


async def test_doctor_schedule_empty_state(client, doctor_token):
    headers = auth(doctor_token)

    r = await client.get("/api/v1/schedule", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["data"] == []

    r_ex = await client.get("/api/v1/schedule/exceptions", headers=headers)
    assert r_ex.status_code == 200
    assert r_ex.json()["data"] == []


async def test_doctor_update_and_get_schedule(client, doctor_token):
    headers = auth(doctor_token)
    payload = [
        {
            "dayOfWeek": 1,
            "startTime": "09:00",
            "endTime": "17:00",
            "slotDuration": 30,
            "isAvailable": True,
        },
        {
            "dayOfWeek": 2,
            "startTime": "10:00",
            "endTime": "16:00",
            "slotDuration": 45,
            "isAvailable": True,
        },
        {
            "dayOfWeek": 3,
            "startTime": "09:00",
            "endTime": "17:00",
            "slotDuration": 30,
            "isAvailable": False,
        },
    ]

    put_res = await client.put("/api/v1/schedule", json=payload, headers=headers)
    assert put_res.status_code == 200, put_res.text
    data = put_res.json()["data"]
    assert len(data) == 3
    assert data[0]["dayOfWeek"] == 1
    assert data[0]["startTime"] == "09:00"
    assert data[0]["slotDuration"] == 30
    assert data[1]["dayOfWeek"] == 2
    assert data[1]["slotDuration"] == 45
    assert data[2]["dayOfWeek"] == 3
    assert data[2]["isAvailable"] is False

    get_res = await client.get("/api/v1/schedule", headers=headers)
    assert get_res.status_code == 200
    get_data = get_res.json()["data"]
    assert len(get_data) == 3
    assert get_data[0]["dayOfWeek"] == 1


async def test_doctor_schedule_exceptions_lifecycle(client, doctor_token):
    headers = auth(doctor_token)

    # 1. Add exception with OFF_DAY matching frontend payload
    add_payload = {
        "exceptionDate": "2026-11-15",
        "reason": "Annual Medical Conference",
        "exceptionType": "OFF_DAY",
        "isAvailable": False,
    }
    create_res = await client.post("/api/v1/schedule/exceptions", json=add_payload, headers=headers)
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()["data"]
    assert created["exceptionDate"] == "2026-11-15"
    assert created["reason"] == "Annual Medical Conference"
    assert created["exceptionType"] == "OFF_DAY"
    assert created["isAvailable"] is False
    exc_id = created["id"]

    # 2. List exceptions
    list_res = await client.get("/api/v1/schedule/exceptions", headers=headers)
    assert list_res.status_code == 200
    excs = list_res.json()["data"]
    assert len(excs) == 1
    assert excs[0]["id"] == exc_id

    # 3. Delete exception
    del_res = await client.delete(f"/api/v1/schedule/exceptions/{exc_id}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["success"] is True

    # 4. Verify list is now empty
    list_after = await client.get("/api/v1/schedule/exceptions", headers=headers)
    assert list_after.status_code == 200
    assert list_after.json()["data"] == []

    # 5. Deleting already deleted exception returns 404
    del_again = await client.delete(f"/api/v1/schedule/exceptions/{exc_id}", headers=headers)
    assert del_again.status_code == 404


async def test_schedule_plural_alias(client, doctor_token):
    headers = auth(doctor_token)

    r_plural = await client.get("/api/v1/schedules", headers=headers)
    assert r_plural.status_code == 200
    assert r_plural.json()["success"] is True

    r_ex_plural = await client.get("/api/v1/schedules/exceptions", headers=headers)
    assert r_ex_plural.status_code == 200
    assert r_ex_plural.json()["success"] is True
