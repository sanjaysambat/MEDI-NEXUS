"""Pytest outline - plug into your existing client/fixtures."""
from modules.hospitals.map_service import haversine_km

def test_haversine_known_distance():
    # Chennai -> Bengaluru ~ 290 km
    assert 280 < haversine_km(13.0827, 80.2707, 12.9716, 77.5946) < 300

def test_only_verified_hospitals_public(client, pending_hospital):
    assert client.get(f"/api/hospitals/{pending_hospital.id}").status_code == 404

def test_search_filters_and_pagination(client, seeded_hospitals):
    r = client.get("/api/hospitals", params={"specialty": "Cardiology", "emergency": True, "size": 2}).json()
    assert len(r["items"]) <= 2 and all(i["emergency_available"] for i in r["items"])

def test_nearby_sorted_and_radius(client, seeded_hospitals):
    r = client.get("/api/hospitals", params={"lat": 13.08, "lon": 80.27, "radius_km": 10}).json()
    d = [i["distance_km"] for i in r["items"]]
    assert d == sorted(d) and all(x <= 10 for x in d)

def test_admin_cannot_edit_other_hospital(client, admin_a_headers, hospital_b):
    assert client.patch(f"/api/admin/hospitals/{hospital_b.id}", json={"phone": "1"}, headers=admin_a_headers).status_code == 403

def test_admin_cannot_self_verify(client, admin_a_headers, hospital_a):
    r = client.post(f"/api/platform-admin/hospitals/{hospital_a.id}/verification", json={"status": "VERIFIED"}, headers=admin_a_headers)
    assert r.status_code == 403

def test_cross_hospital_department_rejected(client, admin_a_headers, hospital_a, dept_of_b, doctor):
    r = client.post(f"/api/admin/hospitals/{hospital_a.id}/doctors", json={"doctor_id": str(doctor.id), "department_id": str(dept_of_b.id)}, headers=admin_a_headers)
    assert r.status_code == 400

def test_emergency_not_invented(client, hospital_no_emergency):
    assert client.get(f"/api/hospitals/{hospital_no_emergency.id}").json()["emergency"] is None
