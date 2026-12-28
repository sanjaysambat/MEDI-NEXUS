import uuid
import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.clinical import LaboratoryRecord, Medicine, Pharmacy
from app.models.profiles import DoctorProfile, PatientProfile, Verification
from app.models.user import Role, User
from tests.conftest import auth, signup


@pytest.fixture
async def clinical_setup(client):
    """Sets up an admin, a verified doctor, Patient A, and Patient B in the test database."""
    # 1. Admin setup
    admin_tok = await signup(client, "admin@medinexus.health", "PATIENT", "System Admin")
    async with SessionLocal() as s:
        admin_user = (await s.execute(select(User).where(User.email == "admin@medinexus.health"))).scalar_one()
        admin_user.role = Role.SYSTEM_ADMIN
        await s.commit()

    # 2. Doctor setup
    doctor_tok = await signup(client, "dr.clinical@medinexus.health", "DOCTOR", "Dr. Clinical")
    async with SessionLocal() as s:
        doc_prof = (await s.execute(select(DoctorProfile).join(User).where(User.email == "dr.clinical@medinexus.health"))).scalar_one()
        doc_prof.verification = Verification.VERIFIED
        doc_prof.specialty = "Internal Medicine"
        doctor_profile_id = str(doc_prof.id)
        await s.commit()

    # 3. Patient A setup
    patient_a_tok = await signup(client, "patient_a@medinexus.health", "PATIENT", "Patient Alice")
    async with SessionLocal() as s:
        p_a = (await s.execute(select(PatientProfile).join(User).where(User.email == "patient_a@medinexus.health"))).scalar_one()
        patient_a_id = str(p_a.id)

    # 4. Patient B setup
    patient_b_tok = await signup(client, "patient_b@medinexus.health", "PATIENT", "Patient Bob")
    async with SessionLocal() as s:
        p_b = (await s.execute(select(PatientProfile).join(User).where(User.email == "patient_b@medinexus.health"))).scalar_one()
        patient_b_id = str(p_b.id)

    return {
        "admin_tok": admin_tok,
        "doctor_tok": doctor_tok,
        "doctor_profile_id": doctor_profile_id,
        "patient_a_tok": patient_a_tok,
        "patient_a_id": patient_a_id,
        "patient_b_tok": patient_b_tok,
        "patient_b_id": patient_b_id,
    }


# ============================================================================
# Step 2: Laboratory API Tests
# ============================================================================

async def test_laboratory_catalogue_and_discovery(client, clinical_setup):
    admin_tok = clinical_setup["admin_tok"]
    patient_tok = clinical_setup["patient_a_tok"]

    # 1. Admin registers a laboratory
    lab_payload = {
        "name": "Metropolis Diagnostic Lab",
        "registrationNumber": "LAB-REG-101",
        "address": "45 Healthcare Blvd",
        "city": "Bengaluru",
        "state": "Karnataka",
        "phone": "+918023456789",
        "email": "lab@metropolis.test",
    }
    create_res = await client.post("/api/v1/laboratory", json=lab_payload, headers=auth(admin_tok))
    assert create_res.status_code == 201
    lab_id = create_res.json()["data"]["id"]
    assert create_res.json()["data"]["verificationStatus"] == "VERIFIED"

    # Non-admin patient cannot register a laboratory (403)
    patient_create_res = await client.post("/api/v1/laboratory", json=lab_payload, headers=auth(patient_tok))
    assert patient_create_res.status_code == 403

    # 2. Admin adds a test to the laboratory catalogue
    test_payload = {
        "name": "Complete Blood Count (CBC)",
        "code": "CBC-01",
        "description": "Measures WBC, RBC, Platelets, and Hemoglobin",
        "price": 350.0,
    }
    test_res = await client.post(f"/api/v1/laboratory/{lab_id}/tests", json=test_payload, headers=auth(admin_tok))
    assert test_res.status_code == 201
    test_id = test_res.json()["data"]["id"]

    # 3. Discovery: List laboratories
    list_res = await client.get("/api/v1/laboratory")
    assert list_res.status_code == 200
    labs = list_res.json()["data"]
    assert len(labs) >= 1
    assert any(l["name"] == "Metropolis Diagnostic Lab" for l in labs)

    # Filter by city
    city_res = await client.get("/api/v1/laboratory?city=Bengaluru")
    assert city_res.status_code == 200
    assert len(city_res.json()["data"]) >= 1

    # Filter by non-existent city
    empty_city_res = await client.get("/api/v1/laboratory?city=Atlantis")
    assert empty_city_res.status_code == 200
    assert len(empty_city_res.json()["data"]) == 0

    # 4. Get laboratory details including tests
    detail_res = await client.get(f"/api/v1/laboratory/{lab_id}")
    assert detail_res.status_code == 200
    lab_detail = detail_res.json()["data"]
    assert lab_detail["id"] == lab_id
    assert len(lab_detail["tests"]) == 1
    assert lab_detail["tests"][0]["name"] == "Complete Blood Count (CBC)"


async def test_patient_laboratory_orders_and_results(client, clinical_setup):
    admin_tok = clinical_setup["admin_tok"]
    patient_a_tok = clinical_setup["patient_a_tok"]

    # Seed lab and test
    lab_res = await client.post(
        "/api/v1/laboratory",
        json={"name": "Apollo Diagnostics", "city": "Mumbai"},
        headers=auth(admin_tok),
    )
    lab_id = lab_res.json()["data"]["id"]

    test_res = await client.post(
        f"/api/v1/laboratory/{lab_id}/tests",
        json={"name": "Lipid Profile", "code": "LIPID", "price": 800.0},
        headers=auth(admin_tok),
    )
    test_id = test_res.json()["data"]["id"]

    # Patient A orders the test
    order_payload = {
        "laboratoryId": lab_id,
        "testIds": [test_id],
        "orderNotes": "Fasting blood sample requested",
    }
    order_res = await client.post("/api/v1/laboratory/orders", json=order_payload, headers=auth(patient_a_tok))
    assert order_res.status_code == 201
    order_data = order_res.json()["data"]
    order_id = order_data["id"]
    assert order_data["status"] == "ordered"
    assert len(order_data["results"]) == 1
    assert order_data["results"][0]["testName"] == "Lipid Profile"

    # Patient A lists their orders
    list_res = await client.get("/api/v1/laboratory/orders", headers=auth(patient_a_tok))
    assert list_res.status_code == 200
    orders = list_res.json()["data"]
    assert len(orders) == 1
    assert orders[0]["id"] == order_id

    # Patient A gets specific order details
    detail_res = await client.get(f"/api/v1/laboratory/orders/{order_id}", headers=auth(patient_a_tok))
    assert detail_res.status_code == 200
    assert detail_res.json()["data"]["id"] == order_id


async def test_cross_patient_laboratory_order_access_denied(client, clinical_setup):
    admin_tok = clinical_setup["admin_tok"]
    patient_a_tok = clinical_setup["patient_a_tok"]
    patient_b_tok = clinical_setup["patient_b_tok"]
    patient_a_id = clinical_setup["patient_a_id"]

    # Seed lab & order for Patient A
    lab_res = await client.post("/api/v1/laboratory", json={"name": "City Lab", "city": "Delhi"}, headers=auth(admin_tok))
    lab_id = lab_res.json()["data"]["id"]
    test_res = await client.post(f"/api/v1/laboratory/{lab_id}/tests", json={"name": "Urine Routine", "price": 200.0}, headers=auth(admin_tok))
    test_id = test_res.json()["data"]["id"]

    order_res = await client.post(
        "/api/v1/laboratory/orders",
        json={"laboratoryId": lab_id, "testIds": [test_id]},
        headers=auth(patient_a_tok),
    )
    order_a_id = order_res.json()["data"]["id"]

    # 1. Patient B attempts to list Patient A's lab orders by passing patient_id -> 403 Forbidden
    cross_list_res = await client.get(f"/api/v1/laboratory/orders?patient_id={patient_a_id}", headers=auth(patient_b_tok))
    assert cross_list_res.status_code == 403

    # 2. Patient B attempts to directly fetch Patient A's order by ID -> 403 Forbidden
    cross_get_res = await client.get(f"/api/v1/laboratory/orders/{order_a_id}", headers=auth(patient_b_tok))
    assert cross_get_res.status_code == 403


# ============================================================================
# Step 3: Pharmacy API Tests
# ============================================================================

async def test_pharmacy_catalogue_and_medicine_search(client, clinical_setup):
    admin_tok = clinical_setup["admin_tok"]
    patient_tok = clinical_setup["patient_a_tok"]

    # 1. Admin registers a pharmacy
    pharm_payload = {
        "name": "MedPlus Chemist",
        "registrationNumber": "PHARM-202",
        "city": "Hyderabad",
        "state": "Telangana",
        "phone": "+914023456789",
    }
    pharm_res = await client.post("/api/v1/pharmacy", json=pharm_payload, headers=auth(admin_tok))
    assert pharm_res.status_code == 201
    pharm_id = pharm_res.json()["data"]["id"]

    # 2. Admin adds a medicine to the formulary
    med_payload = {
        "name": "Paracetamol 500mg",
        "genericName": "Acetaminophen",
        "brandName": "Calpol",
        "strength": "500mg",
        "dosageForm": "Tablet",
        "prescriptionRequired": False,
    }
    med_res = await client.post("/api/v1/pharmacy/medicines", json=med_payload, headers=auth(admin_tok))
    assert med_res.status_code == 201
    med_id = med_res.json()["data"]["id"]

    # 3. List pharmacies and filter
    list_res = await client.get("/api/v1/pharmacy")
    assert list_res.status_code == 200
    assert any(p["name"] == "MedPlus Chemist" for p in list_res.json()["data"])

    # 4. Search medicine catalogue
    search_res = await client.get("/api/v1/pharmacy/medicines?search=Paracetamol")
    assert search_res.status_code == 200
    assert len(search_res.json()["data"]) >= 1
    assert search_res.json()["data"][0]["name"] == "Paracetamol 500mg"

    # Search generic name
    gen_search_res = await client.get("/api/v1/pharmacy/medicines?search=Acetaminophen")
    assert gen_search_res.status_code == 200
    assert len(gen_search_res.json()["data"]) >= 1


async def test_doctor_prescription_and_patient_access(client, clinical_setup):
    admin_tok = clinical_setup["admin_tok"]
    doctor_tok = clinical_setup["doctor_tok"]
    patient_a_tok = clinical_setup["patient_a_tok"]
    patient_a_id = clinical_setup["patient_a_id"]

    # Seed medicine
    med_res = await client.post(
        "/api/v1/pharmacy/medicines",
        json={"name": "Amoxicillin 500mg", "genericName": "Amoxicillin", "dosageForm": "Capsule"},
        headers=auth(admin_tok),
    )
    med_id = med_res.json()["data"]["id"]

    # 1. Doctor creates prescription for Patient A
    rx_payload = {
        "patientId": patient_a_id,
        "notes": "Take after meals for 7 days",
        "items": [
            {
                "medicineId": med_id,
                "dosage": "500mg",
                "frequency": "TID (3 times daily)",
                "duration": "7 days",
                "route": "Oral",
                "instructions": "Drink plenty of water",
            }
        ],
    }
    rx_res = await client.post("/api/v1/pharmacy/prescriptions", json=rx_payload, headers=auth(doctor_tok))
    assert rx_res.status_code == 201
    rx_data = rx_res.json()["data"]
    rx_id = rx_data["id"]
    assert rx_data["status"] == "active"
    assert len(rx_data["items"]) == 1
    assert rx_data["items"][0]["medicineName"] == "Amoxicillin 500mg"

    # 2. Patient cannot create prescription (Doctor only) -> 403 Forbidden
    patient_rx_res = await client.post("/api/v1/pharmacy/prescriptions", json=rx_payload, headers=auth(patient_a_tok))
    assert patient_rx_res.status_code == 403

    # 3. Patient A views their prescriptions
    patient_list_res = await client.get("/api/v1/pharmacy/prescriptions", headers=auth(patient_a_tok))
    assert patient_list_res.status_code == 200
    rxs = patient_list_res.json()["data"]
    assert len(rxs) == 1
    assert rxs[0]["id"] == rx_id

    # 4. Patient A gets prescription details
    detail_res = await client.get(f"/api/v1/pharmacy/prescriptions/{rx_id}", headers=auth(patient_a_tok))
    assert detail_res.status_code == 200
    assert detail_res.json()["data"]["id"] == rx_id


async def test_cross_patient_prescription_access_denied(client, clinical_setup):
    admin_tok = clinical_setup["admin_tok"]
    doctor_tok = clinical_setup["doctor_tok"]
    patient_a_tok = clinical_setup["patient_a_tok"]
    patient_b_tok = clinical_setup["patient_b_tok"]
    patient_a_id = clinical_setup["patient_a_id"]

    # Seed medicine and prescription for Patient A
    med_res = await client.post(
        "/api/v1/pharmacy/medicines",
        json={"name": "Ibuprofen 400mg"},
        headers=auth(admin_tok),
    )
    med_id = med_res.json()["data"]["id"]

    rx_res = await client.post(
        "/api/v1/pharmacy/prescriptions",
        json={"patientId": patient_a_id, "items": [{"medicineId": med_id, "dosage": "400mg"}]},
        headers=auth(doctor_tok),
    )
    rx_a_id = rx_res.json()["data"]["id"]

    # 1. Patient B attempts to list Patient A's prescriptions -> 403 Forbidden
    cross_list_res = await client.get(f"/api/v1/pharmacy/prescriptions?patient_id={patient_a_id}", headers=auth(patient_b_tok))
    assert cross_list_res.status_code == 403

    # 2. Patient B attempts to directly get Patient A's prescription by ID -> 403 Forbidden
    cross_get_res = await client.get(f"/api/v1/pharmacy/prescriptions/{rx_a_id}", headers=auth(patient_b_tok))
    assert cross_get_res.status_code == 403


# ============================================================================
# Step 4: Medical Record API Tests
# ============================================================================

async def test_medical_records_crud_and_clinical_notes(client, clinical_setup):
    doctor_tok = clinical_setup["doctor_tok"]
    patient_a_tok = clinical_setup["patient_a_tok"]
    patient_a_id = clinical_setup["patient_a_id"]

    # 1. Doctor creates clinical medical record for Patient A
    record_payload = {
        "patientId": patient_a_id,
        "recordType": "clinical",
        "title": "Initial Cardiology Assessment",
        "description": "Patient presented with mild chest tightness and fatigue",
        "diagnosisNotes": "Essential hypertension stage 1",
        "clinicalNotes": "Advised lifestyle modifications and scheduled 2-week follow-up",
    }
    create_res = await client.post("/api/v1/medical-records", json=record_payload, headers=auth(doctor_tok))
    assert create_res.status_code == 201
    rec_data = create_res.json()["data"]
    rec_id = rec_data["id"]
    assert rec_data["title"] == "Initial Cardiology Assessment"
    assert rec_data["authoredByClinician"] is True

    # 2. Patient cannot create clinical notes -> 403 Forbidden
    patient_create_res = await client.post("/api/v1/medical-records", json=record_payload, headers=auth(patient_a_tok))
    assert patient_create_res.status_code == 403

    # 3. Patient A retrieves their medical records
    patient_list_res = await client.get("/api/v1/medical-records", headers=auth(patient_a_tok))
    assert patient_list_res.status_code == 200
    records = patient_list_res.json()["data"]
    assert len(records) == 1
    assert records[0]["id"] == rec_id

    # 4. Patient A retrieves specific record detail
    detail_res = await client.get(f"/api/v1/medical-records/{rec_id}", headers=auth(patient_a_tok))
    assert detail_res.status_code == 200
    assert detail_res.json()["data"]["id"] == rec_id

    # 5. Authoring doctor updates clinical notes
    update_payload = {
        "clinicalNotes": "Updated after review: Patient blood pressure stabilized at 128/82 mmHg.",
    }
    update_res = await client.patch(f"/api/v1/medical-records/{rec_id}", json=update_payload, headers=auth(doctor_tok))
    assert update_res.status_code == 200
    assert "stabilized" in update_res.json()["data"]["clinicalNotes"]

    # 6. Patient cannot update clinical notes -> 403 Forbidden
    patient_update_res = await client.patch(f"/api/v1/medical-records/{rec_id}", json=update_payload, headers=auth(patient_a_tok))
    assert patient_update_res.status_code == 403


async def test_cross_patient_medical_record_access_denied(client, clinical_setup):
    doctor_tok = clinical_setup["doctor_tok"]
    patient_a_tok = clinical_setup["patient_a_tok"]
    patient_b_tok = clinical_setup["patient_b_tok"]
    patient_a_id = clinical_setup["patient_a_id"]

    # Doctor creates medical record for Patient A
    create_res = await client.post(
        "/api/v1/medical-records",
        json={"patientId": patient_a_id, "title": "Confidential Psychiatric Evaluation", "clinicalNotes": "Private session notes"},
        headers=auth(doctor_tok),
    )
    rec_a_id = create_res.json()["data"]["id"]

    # 1. Patient B attempts to list Patient A's records by specifying patient_id -> 403 Forbidden
    cross_list_res = await client.get(f"/api/v1/medical-records?patient_id={patient_a_id}", headers=auth(patient_b_tok))
    assert cross_list_res.status_code == 403

    # 2. Patient B attempts to directly access Patient A's record by ID -> 403 Forbidden
    cross_get_res = await client.get(f"/api/v1/medical-records/{rec_a_id}", headers=auth(patient_b_tok))
    assert cross_get_res.status_code == 403


async def test_unauthenticated_and_missing_record_safety(client):
    fake_id = str(uuid.uuid4())

    # 1. Unauthenticated requests are rejected with 401 Unauthorized
    assert (await client.get("/api/v1/medical-records")).status_code == 401
    assert (await client.get(f"/api/v1/medical-records/{fake_id}")).status_code == 401
    assert (await client.get("/api/v1/pharmacy/prescriptions")).status_code == 401
    assert (await client.get("/api/v1/laboratory/orders")).status_code == 401

    # 2. Missing record returns 404 Not Found for public endpoints
    assert (await client.get(f"/api/v1/laboratory/{fake_id}")).status_code == 404
    assert (await client.get(f"/api/v1/pharmacy/{fake_id}")).status_code == 404
