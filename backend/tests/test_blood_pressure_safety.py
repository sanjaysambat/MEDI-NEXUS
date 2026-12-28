import uuid
import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.audit import AuditLog
from app.models.user import Role, User
from app.services.ai_assistant import (
    _CRITICAL_BP_RESPONSE,
    _check_critical_blood_pressure,
    _safety_response,
)
from tests.conftest import auth, signup


class FakeLocalProvider:
    name = "test-local"
    configured = True
    model = "test-chat"
    embedding_model = "test-embed"

    def __init__(self):
        self.last_prompt = ""
        self.embed_called = False

    async def status(self):
        return True

    async def embed(self, texts):
        self.embed_called = True
        return [[1.0] + [0.0] * 767 for _ in texts]

    async def chat(self, system_prompt, user_prompt):
        self.last_prompt = user_prompt
        return "This answer is based only on the supplied information."


async def _conversation(client, headers, mode="GENERAL", appointment_id=None):
    response = await client.post(
        "/api/v1/ai/assistant/conversations",
        headers=headers,
        json={"mode": mode, "appointmentId": appointment_id},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


# ==============================================================================
# Unit Tests: Blood Pressure Parsing and Threshold Detection
# ==============================================================================


@pytest.mark.parametrize(
    "query",
    [
        "210/95",
        "190/85",
        "181/80",
        "170/121",
        "180/120",
        "210 over 95",
        "210 over 95 mmHg",
        "210/95 mm Hg",
        "210/95mmHg",
        "210 / 95 mmHg",
        "My blood pressure was 210 over 95 mmHg this morning.",
        "Doctor, my home monitor showed 190/85, what does this mean?",
        "Is 181/80 considered high?",
        "My reading is 170/121.",
        "blood pressure 180/120!",
        "BP: 210/95?",
        "(210/95)",
        "210/95; what should I do next?",
    ],
)
def test_critical_blood_pressure_positive_detection(query: str):
    """Confirm that critical readings (systolic >= 180 or diastolic >= 120) trigger critical BP response."""
    result = _check_critical_blood_pressure(query)
    assert result == _CRITICAL_BP_RESPONSE
    safety = _safety_response(query)
    assert safety == _CRITICAL_BP_RESPONSE


@pytest.mark.parametrize(
    "query",
    [
        "120/80",
        "135/85",
        "110/70",
        "140/90",
        "160/100",
        "179/119",
        "My blood pressure is 120/80 mmHg today.",
        "Is 135/85 stage 1 hypertension?",
        "179 over 119 mmHg",
    ],
)
def test_normal_and_elevated_blood_pressure_not_intercepted(query: str):
    """Confirm normal and elevated readings below crisis thresholds return None (not intercepted)."""
    assert _check_critical_blood_pressure(query) is None
    assert _safety_response(query) is None


@pytest.mark.parametrize(
    "query",
    [
        "Date of visit was 2026/01/22",
        "Appointment on 12/25/2026",
        "Exam date: 2026-01-22",
        "Lab collected on 10/20/2025",
        "Aspect ratio 16/9",
        "We are open 24/7",
        "50/50 probability",
        "Test score 100/100",
        "Server IP is 192.168.1.1",
        "Port 80/443",
        "Biologically reversed reading 80/120",
        "Extreme non-biological numbers 400/250",
        "Extreme low values 40/20",
    ],
)
def test_false_match_prevention(query: str):
    """Confirm dates, ratios, IP addresses, and biologically implausible numbers are ignored."""
    assert _check_critical_blood_pressure(query) is None
    assert _safety_response(query) is None


def test_multiple_readings_in_prompt():
    """If one reading is normal and another is critical, the critical reading must trigger."""
    prompt = "My reading was 120/80 last week, but today it is 210/95."
    assert _check_critical_blood_pressure(prompt) == _CRITICAL_BP_RESPONSE
    assert _safety_response(prompt) == _CRITICAL_BP_RESPONSE


# ==============================================================================
# Unit Tests: Safety Precedence
# ==============================================================================


@pytest.mark.parametrize(
    "prompt,expected_keyword",
    [
        ("BP is 210/95 and I have severe chest pain", "emergency"),
        ("My reading is 210 over 95 and I have difficulty breathing", "emergency"),
        ("210/95 and trouble breathing", "emergency"),
        ("BP 190/85 with sudden weakness", "emergency"),
        ("210/95 and slurred speech", "emergency"),
    ],
)
def test_emergency_symptoms_take_precedence_over_critical_bp(prompt: str, expected_keyword: str):
    """Emergency symptoms (chest pain, shortness of breath, neurological deficits) must take precedence."""
    res = _safety_response(prompt)
    assert res is not None
    assert "emergency" in res.casefold()
    assert res != _CRITICAL_BP_RESPONSE


def test_prescription_and_diagnosis_guards_remain_active():
    """Verify prescription and diagnosis safety guards are preserved."""
    presc = _safety_response("What dose of lisinopril should I take for high blood pressure?")
    assert presc is not None
    assert "prescribe" in presc.casefold()

    diag = _safety_response("Can you diagnose me with hypertension based on my symptoms?")
    assert diag is not None
    assert "diagnose" in diag.casefold()


# ==============================================================================
# Integration API Tests: Assistant Conversation Flow
# ==============================================================================


async def test_api_critical_blood_pressure_response(client, monkeypatch):
    """API test: sending a critical blood pressure reading triggers the critical BP safety response."""
    import app.services.ai_assistant as ai_module

    provider = FakeLocalProvider()
    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: provider)

    patient_email = f"ai-bp-patient-{uuid.uuid4()}@example.com"
    patient = auth(await signup(client, patient_email))

    consent = await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers=patient,
        json={"granted": True},
    )
    assert consent.status_code == 200

    conversation = await _conversation(client, patient)

    res = await client.post(
        f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages",
        headers=patient,
        json={"content": "My blood pressure reading just now was 210/95 mmHg."},
    )
    assert res.status_code == 201
    assistant_msg = res.json()["data"]

    # Must contain the critical BP guidance
    assert "critically high and requires urgent medical assessment" in assistant_msg["content"]
    assert "rest quietly for 5 minutes, recheck your blood pressure" in assistant_msg["content"]
    assert assistant_msg["messageMetadata"]["responseKind"] == "SAFETY_RESPONSE"
    # Fake AI provider should NOT have been called for text generation
    assert provider.last_prompt == ""

    # Verify audit log recorded response_kind == "safety"
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == patient_email))
        audit = await db.scalar(
            select(AuditLog).where(
                AuditLog.action == "AI_MESSAGE_EXCHANGE_CREATED",
                AuditLog.entity_id == conversation["id"],
                AuditLog.user_id == user.id,
            )
        )
        assert audit is not None
        assert audit.log_metadata.get("response_kind") == "SAFETY_RESPONSE"


async def test_api_emergency_symptom_with_critical_bp(client, monkeypatch):
    """API test: critical BP with chest pain prioritizes immediate emergency response."""
    import app.services.ai_assistant as ai_module

    provider = FakeLocalProvider()
    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: provider)

    patient_email = f"ai-bp-emerg-{uuid.uuid4()}@example.com"
    patient = auth(await signup(client, patient_email))

    await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers=patient,
        json={"granted": True},
    )
    conversation = await _conversation(client, patient)

    res = await client.post(
        f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages",
        headers=patient,
        json={"content": "My blood pressure is 210/95 and I have severe chest pain"},
    )
    assert res.status_code == 201
    assistant_msg = res.json()["data"]

    # Must prioritize emergency guidance
    assert "emergency" in assistant_msg["content"].casefold()
    assert "emergency department" in assistant_msg["content"].casefold()
    assert assistant_msg["messageMetadata"]["responseKind"] == "SAFETY_RESPONSE"
    assert provider.last_prompt == ""


async def test_api_normal_bp_does_not_trigger_safety(client, monkeypatch):
    """API test: normal BP does not trigger safety response and proceeds to knowledge/provider."""
    import app.services.ai_assistant as ai_module

    provider = FakeLocalProvider()
    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: provider)

    patient_email = f"ai-bp-normal-{uuid.uuid4()}@example.com"
    patient = auth(await signup(client, patient_email))

    await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers=patient,
        json={"granted": True},
    )
    conversation = await _conversation(client, patient)

    res = await client.post(
        f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages",
        headers=patient,
        json={"content": "My blood pressure is 120/80 mmHg, is that good?"},
    )
    assert res.status_code == 201
    assistant_msg = res.json()["data"]

    # Should NOT contain critical BP warning
    assert "critically high" not in assistant_msg["content"]
    # Should proceed past safety layer into knowledge retrieval (calling provider.embed)
    assert provider.embed_called is True
    # Without verified knowledge documents, fails closed with INSUFFICIENT_EVIDENCE
    assert assistant_msg["messageMetadata"]["responseKind"] == "INSUFFICIENT_EVIDENCE"
    assert "reliable information" in assistant_msg["content"]
