"""Step 10 tests. Uses an in-memory SQLite DB and stub users/hospitals tables.
In your repo, replace the stubs/fixtures with your real user + auth fixtures."""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Column, Integer, String, Table, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.modules.pharmacy import integration as hub
from app.modules.pharmacy import router as pharmacy_router
from app.modules.pharmacy import service
from app.modules.pharmacy.models import Base, Medicine, Pharmacy, PharmacyInventory, Prescription

for name in (hub.USERS_TABLE, hub.HOSPITALS_TABLE, hub.MEDICAL_RECORDS_TABLE, hub.DOCUMENTS_TABLE):
    if name not in Base.metadata.tables:
        Table(name, Base.metadata, Column("id", Integer, primary_key=True), Column("role", String))

USERS = {1: "patient", 2: "patient", 3: "doctor", 4: "doctor", 5: "pharmacy", 6: "pharmacy", 7: "admin"}


@pytest.fixture()
def env():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    Session = sessionmaker(eng, expire_on_commit=False)
    db = Session()
    current = {"id": 1}
    app = FastAPI()
    app.include_router(pharmacy_router, prefix="/api")
    app.dependency_overrides[hub.get_db] = lambda: db
    app.dependency_overrides[hub.get_current_user] = lambda: SimpleNamespace(id=current["id"], role=USERS[current["id"]])
    hub.configure(doctor_can_prescribe=lambda d, doc, pid: pid == 1)  # doctors may treat patient 1 only
    db.add_all([
        Pharmacy(id=1, name="CityCare Pharmacy", address="1 Main St", city="Chennai", owner_user_id=5,
                 is_verified=True, latitude=13.08, longitude=80.27,
                 operating_hours={d: ["00:00", "23:59"] for d in service.DAYS}),
        Pharmacy(id=2, name="Other Pharmacy", address="2 Side St", city="Madurai", owner_user_id=6),
        Medicine(id=1, name="Paracetamol", generic_name="Acetaminophen", brand_name="Calpol",
                 dosage_form="Tablet", strength="500mg"),
        Medicine(id=2, name="Amoxicillin", dosage_form="Capsule", strength="250mg"),
    ])
    db.commit()
    c = TestClient(app)

    def as_user(uid):
        current["id"] = uid
        return c
    yield SimpleNamespace(c=c, as_user=as_user, db=db)
    db.close()


RX = {"patient_id": 1, "medicine_id": 1, "dosage": "1 tablet", "frequency": "Twice daily",
      "times_per_day": 2, "duration_days": 5}


# ---- pharmacy / medicine --------------------------------------------------
def test_pharmacy_search_and_profile(env):
    c = env.as_user(1)
    assert c.get("/api/pharmacies", params={"q": "citycare"}).json()["total"] == 1
    assert c.get("/api/pharmacies", params={"location": "Madurai"}).json()["items"][0]["id"] == 2
    assert c.get("/api/pharmacies/1").json()["is_open_now"] is True


def test_medicine_search_filters_autocomplete(env):
    c = env.as_user(1)
    assert c.get("/api/medicines", params={"q": "calpol"}).json()["total"] == 1       # brand
    assert c.get("/api/medicines", params={"q": "acetamin"}).json()["total"] == 1     # generic
    assert c.get("/api/medicines", params={"dosage_form": "Capsule"}).json()["items"][0]["name"] == "Amoxicillin"
    assert c.get("/api/medicines", params={"q": "%"}).json()["total"] == 0            # wildcard escaped
    assert [m["name"] for m in c.get("/api/medicines/autocomplete", params={"q": "par"}).json()] == ["Paracetamol"]
    assert c.get("/api/medicines/autocomplete", params={"q": "p"}).status_code == 422


def test_inventory_visibility_and_availability_filter(env):
    c = env.as_user(5)
    r = c.put("/api/pharmacies/1/inventory/1", json={"quantity": 3, "low_stock_threshold": 10})
    assert r.status_code == 200 and r.json()["status"] == "LIMITED" and r.json()["quantity"] == 3
    # another pharmacy cannot edit it
    assert env.as_user(6).put("/api/pharmacies/1/inventory/1", json={"quantity": 99}).status_code == 403
    # patient sees label only
    item = env.as_user(1).get("/api/pharmacies/1/inventory").json()["items"][0]
    assert item["availability"] == "Limited Availability" and "quantity" not in item
    # availability filters
    assert env.c.get("/api/pharmacies", params={"medicine_id": 1}).json()["total"] == 1
    assert env.c.get("/api/pharmacies", params={"medicine_id": 2}).json()["total"] == 0
    assert env.c.get("/api/medicines", params={"pharmacy_id": 1, "available": True}).json()["total"] == 1


def test_expired_batch_is_unavailable(env):
    c = env.as_user(5)
    r = c.put("/api/pharmacies/1/inventory/1", json={"quantity": 50, "expiry_date": str(date.today() - timedelta(days=1))})
    assert r.json()["status"] == "UNAVAILABLE"


# ---- prescriptions ---------------------------------------------------------
def test_prescription_authorization(env):
    c = env.as_user(3)
    rx = c.post("/api/prescriptions", json=RX)
    assert rx.status_code == 201
    rid = rx.json()["id"]
    assert env.as_user(4).post("/api/prescriptions", json={**RX, "patient_id": 2}).status_code == 403  # not authorized
    assert env.as_user(1).post("/api/prescriptions", json=RX).status_code == 403                      # patients can't prescribe
    assert env.as_user(1).get(f"/api/prescriptions/{rid}").status_code == 200
    assert env.as_user(2).get(f"/api/prescriptions/{rid}").status_code == 404   # cross-patient
    assert env.as_user(4).get(f"/api/prescriptions/{rid}").status_code == 404   # other doctor
    assert env.as_user(7).get(f"/api/prescriptions/{rid}").status_code == 404   # admin: no clinical content
    assert env.as_user(2).get("/api/prescriptions").json()["total"] == 0


def test_status_rules_and_expiry(env):
    rid = env.as_user(3).post("/api/prescriptions", json=RX).json()["id"]
    assert env.as_user(1).patch(f"/api/prescriptions/{rid}/status", json={"status": "COMPLETED"}).status_code == 403
    assert env.as_user(3).patch(f"/api/prescriptions/{rid}/status", json={"status": "EXPIRED"}).status_code == 409
    assert env.as_user(3).patch(f"/api/prescriptions/{rid}/status", json={"status": "COMPLETED"}).json()["status"] == "COMPLETED"
    assert env.as_user(3).patch(f"/api/prescriptions/{rid}/status", json={"status": "CANCELLED"}).status_code == 409
    # business-rule expiry
    rid2 = env.as_user(3).post("/api/prescriptions", json=RX).json()["id"]
    assert service.expire_due_prescriptions(env.db, today=date.today() + timedelta(days=30)) == 1
    assert env.db.get(Prescription, rid2).status == "EXPIRED"


# ---- medications + reminders ---------------------------------------------------
def test_medications_buckets_and_summary(env):
    env.as_user(3).post("/api/prescriptions", json=RX)
    c = env.as_user(1)
    assert c.get("/api/medications", params={"bucket": "current"}).json()["total"] == 1
    assert c.get("/api/medications", params={"bucket": "completed"}).json()["total"] == 0
    assert c.get("/api/medications/summary").json()["active_count"] == 1
    assert env.as_user(3).get("/api/medications").status_code == 403
    assert env.as_user(2).get("/api/medications").json()["total"] == 0


def test_reminders_follow_prescribed_schedule(env):
    rid = env.as_user(3).post("/api/prescriptions", json=RX).json()["id"]  # twice daily
    c = env.as_user(1)
    for t in ("08:00:00", "20:00:00"):
        assert c.post("/api/medication-reminders", json={"prescription_id": rid, "remind_time": t}).status_code == 201
    assert c.post("/api/medication-reminders", json={"prescription_id": rid, "remind_time": "13:00:00"}).status_code == 409
    assert env.as_user(2).post("/api/medication-reminders", json={"prescription_id": rid, "remind_time": "09:00:00"}).status_code == 404
    assert c.get("/api/medications/summary").json()["next_reminder"] is not None
    first = c.get("/api/medication-reminders").json()[0]["id"]
    assert env.as_user(2).delete(f"/api/medication-reminders/{first}").status_code == 404
    assert c.delete(f"/api/medication-reminders/{first}").status_code == 204


def test_hooks_called_and_no_medicine_in_notification(env):
    calls = {"timeline": [], "notify": [], "audit": []}
    hub.configure(timeline=lambda *a: calls["timeline"].append(a),
                  notify=lambda db, uid, ev, payload: calls["notify"].append((ev, payload)),
                  audit=lambda db, u, action, rt, rid, meta: calls["audit"].append(action))
    env.as_user(3).post("/api/prescriptions", json=RX)
    assert calls["timeline"][0][2] == "PRESCRIPTION_ADDED"
    assert calls["notify"][0][0] == "PRESCRIPTION_CREATED" and "medicine" not in str(calls["notify"][0][1])
    assert "PRESCRIPTION_CREATED" in calls["audit"]
