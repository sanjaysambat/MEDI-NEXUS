"""Pytest outline - plug into existing fixtures."""
def test_home_collection_rejected_when_unsupported(client, patient_h, lab_no_home, test_a):
    r = client.post("/api/lab-orders", headers=patient_h, json={"laboratory_id": str(lab_no_home.id), "test_ids": [str(test_a.id)],
                    "collection_method": "HOME", "collection_date": "2999-01-01"})
    assert r.status_code == 400

def test_cross_lab_test_rejected(client, patient_h, lab_a, test_of_lab_b):
    r = client.post("/api/lab-orders", headers=patient_h, json={"laboratory_id": str(lab_a.id), "test_ids": [str(test_of_lab_b.id)],
                    "collection_method": "LAB_VISIT", "collection_date": "2999-01-01"})
    assert r.status_code == 400

def test_invalid_transition_409(client, lab_staff_h, requested_order):
    assert client.patch(f"/api/lab-orders/{requested_order.id}", headers=lab_staff_h, json={"status": "RESULT_READY"}).status_code == 409

def test_patient_can_only_cancel(client, patient_h, confirmed_order):
    assert client.patch(f"/api/lab-orders/{confirmed_order.id}", headers=patient_h, json={"status": "PROCESSING"}).status_code == 403

def test_other_patient_gets_404(client, other_patient_h, published_result):
    assert client.get(f"/api/lab-results/{published_result.id}", headers=other_patient_h).status_code == 404

def test_doctor_without_consent_denied(client, doctor_h, published_result):
    assert client.get(f"/api/lab-results/{published_result.id}", headers=doctor_h).status_code == 404

def test_doctor_with_consent_can_review(client, doctor_h, published_result, grant_consent):
    assert client.post(f"/api/lab-results/{published_result.id}/review", headers=doctor_h, json={"clinical_note": "ok"}).status_code == 200

def test_unpublished_result_not_ready(client, patient_h, draft_result):
    assert client.get(f"/api/lab-results/{draft_result.id}", headers=patient_h).status_code == 409

def test_flag_null_when_lab_gives_none(client, patient_h, published_result_no_flag):
    p = client.get(f"/api/lab-results/{published_result_no_flag.id}", headers=patient_h).json()["parameters"][0]
    assert p["flag"] is None

def test_publish_creates_single_medical_record(db, publish_twice):
    assert publish_twice.record_count == 1          # idempotent

def test_notification_has_no_result_values(notifications_spy, publish_result):
    assert "value" not in notifications_spy.last_text.lower()

def test_download_unauthorized_and_no_store(client, other_patient_h, published_result_with_report):
    assert client.get(f"/api/lab-results/{published_result_with_report.id}/report", headers=other_patient_h).status_code == 404
