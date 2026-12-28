import uuid
from datetime import UTC, datetime, timedelta

from app.core.database import SessionLocal
from app.models.clinical import MedicalRecord
from app.models.profiles import PatientProfile
from app.models.user import Role, User
from sqlalchemy import select

from tests.conftest import auth, signup


class FakeLocalProvider:
    name = "test-local"
    configured = True
    model = "test-chat"
    embedding_model = "test-embed"

    def __init__(self):
        self.last_prompt = ""

    async def status(self):
        return True

    async def embed(self, texts):
        return [[1.0] + [0.0] * 767 for _ in texts]

    async def chat(self, system_prompt, user_prompt):
        assert "not a clinician" in system_prompt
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


async def _patient_record(email):
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email))
        patient = await db.scalar(select(PatientProfile).where(PatientProfile.user_id == user.id))
        if patient is None:
            patient = PatientProfile(user_id=user.id)
            db.add(patient)
            await db.flush()
        record = MedicalRecord(
            patient_id=patient.id,
            record_type="clinical",
            title="Annual checkup",
            description="The patient reported seasonal allergies.",
            clinical_notes="Follow-up as needed.",
        )
        db.add(record)
        await db.commit()
        return patient.id


async def test_ai_without_local_model_fails_closed_but_keeps_safety_guidance(
    client, monkeypatch
):
    import app.services.ai_assistant as ai_module
    from app.services.ai_provider import LocalAIProvider

    monkeypatch.setattr(ai_module, "get_ai_provider", LocalAIProvider)
    patient = auth(await signup(client, f"ai-disabled-{uuid.uuid4()}@example.com"))
    consent = await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers=patient,
        json={"granted": True},
    )
    assert consent.status_code == 200
    assert (await client.get(
        "/api/v1/ai/assistant/context-consent", headers=patient
    )).json()["data"]["granted"] is True
    conversation = await _conversation(client, patient)

    unavailable = await client.post(
        f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages",
        headers=patient,
        json={"content": "Explain a common medical term"},
    )
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["code"] == "AI_PROVIDER_UNAVAILABLE"
    assert (await client.get(
        f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages",
        headers=patient,
    )).json()["data"] == []

    emergency = await client.post(
        f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages",
        headers=patient,
        json={"content": "I have severe chest pain"},
    )
    assert emergency.status_code == 201
    assert "emergency" in emergency.json()["data"]["content"].lower()
    assert emergency.json()["data"]["messageMetadata"]["responseKind"] == "SAFETY_RESPONSE"


async def test_patient_context_requires_consent_and_is_private(client, monkeypatch):
    import app.services.ai_assistant as ai_module

    provider = FakeLocalProvider()
    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: provider)
    email = f"ai-record-{uuid.uuid4()}@example.com"
    patient = auth(await signup(client, email))
    patient_id = await _patient_record(email)
    conversation = await _conversation(client, patient, "PATIENT_RECORD")
    path = f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages"
    payload = {"content": "Summarize my medical history"}

    forbidden = await client.post(path, headers=patient, json=payload)
    assert forbidden.status_code == 403

    granted = await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers=patient,
        json={"granted": True},
    )
    assert granted.status_code == 200
    answer = await client.post(path, headers=patient, json=payload)
    assert answer.status_code == 201, answer.text
    metadata = answer.json()["data"]["messageMetadata"]
    assert metadata["citations"][0]["type"] == "PATIENT_RECORD"
    assert "seasonal allergies" in provider.last_prompt
    assert str(patient_id) not in provider.last_prompt

    outsider = auth(await signup(client, f"ai-outsider-{uuid.uuid4()}@example.com"))
    denied = await client.get(
        f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages",
        headers=outsider,
    )
    assert denied.status_code == 404


async def test_verified_knowledge_is_cited_and_unverified_content_is_not_used(
    client, monkeypatch
):
    import app.services.ai_assistant as ai_module

    provider = FakeLocalProvider()
    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: provider)
    admin = auth(await signup(client, f"ai-admin-{uuid.uuid4()}@example.com"))
    verifier_email = f"ai-verifier-{uuid.uuid4()}@example.com"
    verifier = auth(await signup(client, verifier_email))
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email.like("ai-admin-%@example.com")))
        user.role = Role.SYSTEM_ADMIN
        verifying_user = await db.scalar(select(User).where(User.email == verifier_email))
        verifying_user.role = Role.SYSTEM_ADMIN
        await db.commit()

    created = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers=admin,
        json={
            "title": "Public health information",
            "sourceUrl": "https://health.example.org/guidance",
            "sourceType": "GOVERNMENT_HEALTH",
            "publisher": "Example Public Health Authority",
            "version": "2025.1",
            "language": "en",
            "category": "general-health",
            "sourceText": (
                "# Health information\n\n"
                "This reviewed information explains basic health terminology "
                "and when people should consult a qualified healthcare professional."
            ),
        },
    )
    assert created.status_code == 201, created.text
    document_id = created.json()["data"]["id"]
    assert created.json()["data"]["status"] == "PENDING"

    patient = auth(await signup(client, f"ai-reader-{uuid.uuid4()}@example.com"))
    conversation = await _conversation(client, patient)
    no_source = await client.post(
        f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages",
        headers=patient,
        json={"content": "Explain health terminology"},
    )
    assert no_source.status_code == 201
    assert no_source.json()["data"]["messageMetadata"]["responseKind"] == "INSUFFICIENT_EVIDENCE"
    assert no_source.json()["data"]["messageMetadata"]["citations"] == []

    verified = await client.post(
        f"/api/v1/ai/knowledge/documents/{document_id}/verify", headers=verifier
    )
    assert verified.status_code == 200, verified.text
    answer = await client.post(
        f"/api/v1/ai/assistant/conversations/{conversation['id']}/messages",
        headers=patient,
        json={"content": "Explain health terminology"},
    )
    assert answer.status_code == 201, answer.text
    citation = answer.json()["data"]["messageMetadata"]["citations"][0]
    assert citation["sourceUrl"] == "https://health.example.org/guidance"
    assert citation["publisher"] == "Example Public Health Authority"


async def test_unrelated_role_cannot_access_assistant_or_ingest(client):
    email = f"ai-hospital-{uuid.uuid4()}@example.com"
    user = auth(await signup(client, email))
    async with SessionLocal() as db:
        account = await db.scalar(select(User).where(User.email == email))
        account.role = Role.HOSPITAL_ADMIN
        await db.commit()
    status = await client.get("/api/v1/ai/assistant/status", headers=user)
    assert status.status_code == 403
    ingest = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers=user,
        json={},
    )
    assert ingest.status_code == 422


async def test_doctor_context_requires_appointment_and_revocable_consent(
    client, verified_doctor, monkeypatch
):
    import app.services.ai_assistant as ai_module

    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: FakeLocalProvider())
    doctor_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "doc@example.com", "password": "StrongPass123!"},
    )
    doctor = auth(doctor_login.json()["data"])
    patient = auth(await signup(client, f"ai-patient-{uuid.uuid4()}@example.com"))
    start = datetime.now(UTC) + timedelta(days=3)
    start = start.replace(hour=10, minute=0, second=0, microsecond=0)
    while start.weekday() > 4:
        start += timedelta(days=1)
    appointment = await client.post(
        "/api/v1/appointments",
        headers=patient,
        json={"doctorId": verified_doctor, "startTime": start.isoformat()},
    )
    assert appointment.status_code == 201, appointment.text
    appointment_id = appointment.json()["data"]["id"]

    unrelated_email = f"ai-unrelated-doctor-{uuid.uuid4()}@example.com"
    unrelated = auth(await signup(client, unrelated_email, "DOCTOR"))
    denied = await client.post(
        "/api/v1/ai/assistant/conversations",
        headers=unrelated,
        json={"mode": "DOCTOR_CLINICAL_DRAFT", "appointmentId": appointment_id},
    )
    assert denied.status_code == 404

    created = await _conversation(
        client, doctor, "DOCTOR_CLINICAL_DRAFT", appointment_id
    )
    path = f"/api/v1/ai/assistant/conversations/{created['id']}/messages"
    denied_message = await client.post(
        path, headers=doctor, json={"content": "Prepare a clinical note draft"}
    )
    assert denied_message.status_code == 403

    granted = await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers=patient,
        json={"granted": True},
    )
    assert granted.status_code == 200
    sent = await client.post(
        path, headers=doctor, json={"content": "Prepare a clinical note draft"}
    )
    assert sent.status_code == 201
    assert sent.json()["data"]["messageMetadata"]["responseKind"] == "INSUFFICIENT_PATIENT_CONTEXT"

    revoked = await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers=patient,
        json={"granted": False},
    )
    assert revoked.status_code == 200
    history = await client.get(path, headers=doctor)
    assert history.status_code == 403


async def test_pgvector_query_serialization():
    from app.models.ai_knowledge import AI_VECTOR_DIMENSIONS, AIKnowledgeChunk
    from pgvector.sqlalchemy import Vector
    from sqlalchemy import Float, cast, literal
    from sqlalchemy.dialects import postgresql

    query_vector = [0.05] * AI_VECTOR_DIMENSIONS
    distance = AIKnowledgeChunk.embedding.op("<=>", return_type=Float)(
        cast(literal(str(query_vector)), Vector(AI_VECTOR_DIMENSIONS))
    )
    assert isinstance(distance.type, Float)
    compiled = distance.compile(dialect=postgresql.dialect())
    # Ensure parameter is serialized as text/str, not a raw list
    param_val = compiled.params[list(compiled.params.keys())[0]]
    assert isinstance(param_val, str)
    assert param_val.startswith("[") and param_val.endswith("]")


async def test_knowledge_list_denies_non_admin(client):
    patient_email = f"ai-list-patient-{uuid.uuid4()}@example.com"
    patient = auth(await signup(client, patient_email))
    denied_patient = await client.get("/api/v1/ai/knowledge/documents", headers=patient)
    assert denied_patient.status_code == 403

    doctor_email = f"ai-list-doctor-{uuid.uuid4()}@example.com"
    doctor = auth(await signup(client, doctor_email, "DOCTOR"))
    denied_doctor = await client.get("/api/v1/ai/knowledge/documents", headers=doctor)
    assert denied_doctor.status_code == 403


async def test_knowledge_list_admin_pagination_filtering_and_chunk_counts(
    client, monkeypatch
):
    import app.services.ai_assistant as ai_module

    provider = FakeLocalProvider()
    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: provider)

    admin_email = f"ai-list-admin-{uuid.uuid4()}@example.com"
    admin = auth(await signup(client, admin_email))
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == admin_email))
        user.role = Role.SYSTEM_ADMIN
        await db.commit()

    # Initial check on empty/pre-existing list
    initial_res = await client.get("/api/v1/ai/knowledge/documents", headers=admin)
    assert initial_res.status_code == 200
    initial_total = initial_res.json()["data"]["total"]

    # Ingest document 1
    doc1_payload = {
        "title": "Public Health Nutrition Overview",
        "sourceUrl": "https://health.example.org/nutrition",
        "sourceType": "GOVERNMENT_HEALTH",
        "publisher": "Example Health Organization",
        "version": "2026.1",
        "language": "en",
        "category": "nutrition",
        "sourceText": (
            "# Nutrition Guidelines\n\n"
            "Balanced diet rich in whole foods supports metabolic and long-term cardiovascular health."
        ),
    }
    created1 = await client.post("/api/v1/ai/knowledge/documents", headers=admin, json=doc1_payload)
    assert created1.status_code == 201
    doc1_id = created1.json()["data"]["id"]

    # Ingest document 2
    doc2_payload = {
        "title": "Public Health Exercise Basics",
        "sourceUrl": "https://health.example.org/exercise",
        "sourceType": "GOVERNMENT_HEALTH",
        "publisher": "Example Sports Medicine Authority",
        "version": "2026.1",
        "language": "en",
        "category": "exercise",
        "sourceText": (
            "# Physical Activity Basics\n\n"
            "Regular aerobic exercise of at least 150 minutes per week supports health."
        ),
    }
    created2 = await client.post("/api/v1/ai/knowledge/documents", headers=admin, json=doc2_payload)
    assert created2.status_code == 201

    # Verify listing with limit and offset
    list_res = await client.get("/api/v1/ai/knowledge/documents?limit=1&offset=0", headers=admin)
    assert list_res.status_code == 200
    data = list_res.json()["data"]
    assert len(data["items"]) == 1
    assert data["limit"] == 1
    assert data["offset"] == 0
    assert data["total"] == initial_total + 2

    # Verify document item fields and chunk count
    first_item = data["items"][0]
    assert "id" in first_item
    assert "title" in first_item
    assert "sourceUrl" in first_item
    assert "contentHash" in first_item
    assert "status" in first_item
    assert "chunkCount" in first_item
    assert first_item["chunkCount"] >= 1
    assert "sourceText" not in first_item  # Not exposed in summary listing

    # Verify status filtering: PENDING vs VERIFIED
    pending_res = await client.get("/api/v1/ai/knowledge/documents?status=PENDING", headers=admin)
    assert pending_res.status_code == 200
    for item in pending_res.json()["data"]["items"]:
        assert item["status"] == "PENDING"


async def test_knowledge_duplicate_content_rejected(client, monkeypatch):
    import app.services.ai_assistant as ai_module

    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: FakeLocalProvider())
    admin_email = f"ai-dup-admin-{uuid.uuid4()}@example.com"
    admin = auth(await signup(client, admin_email))
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == admin_email))
        user.role = Role.SYSTEM_ADMIN
        await db.commit()

    shared_text = (
        "# Duplicate Test Guidance\n\n"
        "This is unique content intended to test SHA-256 deduplication in the knowledge engine."
    )
    payload1 = {
        "title": "First Ingestion Document",
        "sourceUrl": "https://cdc.example.gov/dup1",
        "sourceType": "GOVERNMENT_HEALTH",
        "publisher": "Example Health Agency",
        "version": "1.0",
        "language": "en",
        "category": "preventive",
        "sourceText": shared_text,
    }
    first = await client.post("/api/v1/ai/knowledge/documents", headers=admin, json=payload1)
    assert first.status_code == 201

    payload2 = {
        "title": "Second Ingestion Attempt",
        "sourceUrl": "https://cdc.example.gov/dup2",
        "sourceType": "GOVERNMENT_HEALTH",
        "publisher": "Different Agency",
        "version": "2.0",
        "language": "en",
        "category": "preventive",
        "sourceText": shared_text,
    }
    second = await client.post("/api/v1/ai/knowledge/documents", headers=admin, json=payload2)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "DUPLICATE_KNOWLEDGE_DOCUMENT"


async def test_knowledge_metadata_validation(client):
    admin_email = f"ai-val-admin-{uuid.uuid4()}@example.com"
    admin = auth(await signup(client, admin_email))
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == admin_email))
        user.role = Role.SYSTEM_ADMIN
        await db.commit()

    valid_text = "# Valid\n\nThis text is longer than forty characters for validation testing."

    # 1. Non-HTTPS source URL
    insecure = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers=admin,
        json={
            "title": "Insecure Source",
            "sourceUrl": "http://insecure.example.org/test",
            "sourceType": "GOVERNMENT_HEALTH",
            "publisher": "Test Agency",
            "version": "1.0",
            "language": "en",
            "category": "general",
            "sourceText": valid_text,
        },
    )
    assert insecure.status_code == 422

    # 2. Short source text (< 40 characters)
    short_text = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers=admin,
        json={
            "title": "Short Source",
            "sourceUrl": "https://secure.example.org/test",
            "sourceType": "GOVERNMENT_HEALTH",
            "publisher": "Test Agency",
            "version": "1.0",
            "language": "en",
            "category": "general",
            "sourceText": "Too short",
        },
    )
    assert short_text.status_code == 422

    # 3. Invalid source type enum
    invalid_type = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers=admin,
        json={
            "title": "Invalid Type",
            "sourceUrl": "https://secure.example.org/test",
            "sourceType": "UNVERIFIED_BLOG",
            "publisher": "Test Agency",
            "version": "1.0",
            "language": "en",
            "category": "general",
            "sourceText": valid_text,
        },
    )
    assert invalid_type.status_code == 422


async def test_knowledge_embedding_dimension_mismatch(client, monkeypatch):
    import app.services.ai_assistant as ai_module

    class MismatchedProvider(FakeLocalProvider):
        async def embed(self, texts):
            # Return 384 dimensions instead of expected 768
            return [[1.0] + [0.0] * 383 for _ in texts]

    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: MismatchedProvider())
    admin_email = f"ai-dim-admin-{uuid.uuid4()}@example.com"
    admin = auth(await signup(client, admin_email))
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == admin_email))
        user.role = Role.SYSTEM_ADMIN
        await db.commit()

    res = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers=admin,
        json={
            "title": "Dimension Test Document",
            "sourceUrl": "https://agency.example.org/dim",
            "sourceType": "GOVERNMENT_HEALTH",
            "publisher": "Agency",
            "version": "1.0",
            "language": "en",
            "category": "general",
            "sourceText": "# Dimension Test\n\nThis source text tests embedding dimension rejection.",
        },
    )
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "AI_EMBEDDING_DIMENSION_MISMATCH"


async def test_knowledge_dual_control_and_audit_logging(client, monkeypatch):
    import app.services.ai_assistant as ai_module
    from app.models.audit import AuditLog

    monkeypatch.setattr(ai_module, "get_ai_provider", lambda: FakeLocalProvider())

    admin1_email = f"ai-admin1-{uuid.uuid4()}@example.com"
    admin1 = auth(await signup(client, admin1_email))

    admin2_email = f"ai-admin2-{uuid.uuid4()}@example.com"
    admin2 = auth(await signup(client, admin2_email))

    async with SessionLocal() as db:
        u1 = await db.scalar(select(User).where(User.email == admin1_email))
        u1.role = Role.SYSTEM_ADMIN
        u2 = await db.scalar(select(User).where(User.email == admin2_email))
        u2.role = Role.SYSTEM_ADMIN
        await db.commit()

    # Step 1: Admin 1 ingests document
    created = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers=admin1,
        json={
            "title": "Dual Control Health Protocol",
            "sourceUrl": "https://protocol.example.org/dual",
            "sourceType": "CLINICAL_GUIDELINE",
            "publisher": "Clinical Guideline Consortium",
            "version": "1.0",
            "language": "en",
            "category": "clinical-care",
            "sourceText": "# Clinical Protocol\n\nDual control ensures safety and independence in healthcare AI.",
        },
    )
    assert created.status_code == 201
    doc_id = created.json()["data"]["id"]
    assert created.json()["data"]["status"] == "PENDING"

    # Step 2: Admin 1 attempts self-verification -> Must be 403 Forbidden
    self_verify = await client.post(
        f"/api/v1/ai/knowledge/documents/{doc_id}/verify",
        headers=admin1,
    )
    assert self_verify.status_code == 403

    # Step 3: Admin 2 (different admin) verifies -> Must succeed (200 OK)
    independent_verify = await client.post(
        f"/api/v1/ai/knowledge/documents/{doc_id}/verify",
        headers=admin2,
    )
    assert independent_verify.status_code == 200
    assert independent_verify.json()["data"]["status"] == "VERIFIED"

    # Step 4: Verify audit logs exist for both actions
    async with SessionLocal() as db:
        ingest_audit = await db.scalar(
            select(AuditLog).where(
                AuditLog.action == "AI_KNOWLEDGE_DOCUMENT_INGESTED",
                AuditLog.entity_id == str(doc_id),
            )
        )
        assert ingest_audit is not None
        assert ingest_audit.user_id == u1.id

        verify_audit = await db.scalar(
            select(AuditLog).where(
                AuditLog.action == "AI_KNOWLEDGE_DOCUMENT_VERIFIED",
                AuditLog.entity_id == str(doc_id),
            )
        )
        assert verify_audit is not None
        assert verify_audit.user_id == u2.id




