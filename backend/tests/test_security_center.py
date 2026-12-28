import uuid

from tests.conftest import auth, signup


async def test_security_center_tracks_sessions_and_privacy_summary(client):
    email = f"security-{uuid.uuid4()}@example.com"
    patient = auth(await signup(client, email, role="PATIENT", name="Secure Patient"))

    first = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass123!"},
        headers={"User-Agent": "Test Browser/1.0"},
    )
    assert first.status_code == 200, first.text

    privacy = await client.get("/api/v1/security/privacy", headers=patient)
    assert privacy.status_code == 200, privacy.text
    payload = privacy.json()["data"]
    assert payload["securityMode"] in {"ZERO_TRUST", "HYBRID"}
    assert payload["activeSessions"] >= 1
    assert payload["consentSummary"]["totalConsentEntries"] >= 0

    sessions = await client.get("/api/v1/security/sessions", headers=patient)
    assert sessions.status_code == 200, sessions.text
    assert sessions.json()["data"]
