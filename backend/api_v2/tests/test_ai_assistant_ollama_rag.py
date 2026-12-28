"""MediNexus AI API v2 - Task 26 Local Ollama, Embeddings & RAG Clinical AI Tests.

Tests local Ollama provider behavior, 768-dim embedding validation, governance-verified
RAG retrieval, consent & cross-patient/doctor/hospital isolation, honest insufficient-evidence
handling, and clinical safety interceptors using isolated SQLite async tests and MockTransport.
"""

from datetime import date, datetime, timedelta, timezone
import json
import uuid

import httpx
from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.ai_assistant import get_local_ai_provider
from app.core.security import hash_password
from app.main import app
from app.models.ai_knowledge import AIConversation, AIKnowledgeChunk, AIKnowledgeDocument
from app.models.appointment import Appointment, AppointmentStatus, AppointmentType
from app.models.audit import AuditLog
from app.models.doctor import DoctorProfile, VerificationStatus
from app.models.hospital import Hospital, HospitalType
from app.models.medical_record import MedicalRecord
from app.models.patient import PatientProfile
from app.models.user import Role, User
from app.models.vitals import PatientVital
from app.services.ai_assistant import clear_ai_rate_limit_cache
from app.services.ai_provider import AIProviderError, OllamaProvider


def _make_unit_vector(seed_index: int = 0, dims: int = 768) -> list[float]:
    vec = [0.01] * dims
    vec[seed_index % dims] = 0.99
    return vec


async def _login(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def _create_user(
    db: AsyncSession,
    *,
    email: str,
    role: Role,
    full_name: str,
    password: str = "TestPass123!",
) -> User:
    user = User(
        id=uuid.uuid4(),
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name,
        phone="+15550001111",
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


def _build_mock_ollama_provider(
    *,
    tags_models: list[dict] | None = None,
    chat_reply: str = "Local clinical explanation based on verified guidance.",
    embed_vector: list[float] | None = None,
    captured_prompts: list[list[dict[str, str]]] | None = None,
    unreachable: bool = False,
    timeout_chat: bool = False,
    malformed_chat_json: bool = False,
    stream_tokens: list[str] | None = None,
) -> OllamaProvider:
    if tags_models is None:
        tags_models = [
            {"name": "llama3.2:3b", "capabilities": ["completion", "tools"]},
            {"name": "nomic-embed-text:latest", "capabilities": ["embedding"]},
        ]

    def handler(request: httpx.Request) -> httpx.Response:
        if unreachable:
            raise httpx.ConnectError("Connection refused", request=request)

        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": tags_models})

        if request.url.path == "/api/embed":
            payload = json.loads(request.content.decode("utf-8"))
            text = str(payload.get("input", "")).lower()
            if embed_vector is not None:
                vec = embed_vector
            elif "hypertension" in text or "blood pressure" in text:
                vec = _make_unit_vector(3)
            elif "diabetes" in text or "a1c" in text:
                vec = _make_unit_vector(10)
            else:
                vec = _make_unit_vector(99)
            return httpx.Response(200, json={"embeddings": [vec]})

        if request.url.path == "/api/chat":
            if timeout_chat:
                raise httpx.ReadTimeout("Inference timeout", request=request)
            if malformed_chat_json:
                return httpx.Response(200, content=b"{invalid json", headers={"content-type": "application/json"})
            payload = json.loads(request.content.decode("utf-8"))
            if captured_prompts is not None:
                captured_prompts.append(payload.get("messages", []))
            if payload.get("stream") is True:
                tokens = stream_tokens or ["Hello ", "from local Ollama."]
                lines = [json.dumps({"message": {"content": t}, "done": False}) for t in tokens]
                lines.append(json.dumps({"message": {"content": ""}, "done": True}))
                body = "\n".join(lines).encode("utf-8")
                return httpx.Response(200, content=body, headers={"content-type": "application/x-ndjson"})
            return httpx.Response(
                200,
                json={
                    "model": payload.get("model", "llama3.2:3b"),
                    "message": {"role": "assistant", "content": chat_reply},
                    "done": True,
                },
            )

        return httpx.Response(404)

    return OllamaProvider(
        base_url="http://127.0.0.1:11434",
        chat_model="llama3.2:3b",
        embedding_model="nomic-embed-text:latest",
        expected_dimensions=768,
        transport=httpx.MockTransport(handler),
    )


@pytest.fixture(autouse=True)
def _cleanup_ai_state():
    clear_ai_rate_limit_cache()
    yield
    app.dependency_overrides.pop(get_local_ai_provider, None)
    clear_ai_rate_limit_cache()


# ---------------------------------------------------------------------------
# 1. Local Ollama Provider Unit & Failure Guard Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ollama_provider_blocks_remote_cloud_urls():
    with pytest.raises(AIProviderError) as exc:
        OllamaProvider(
            base_url="https://api.openai.com/v1",
            chat_model="gpt-4",
            embedding_model="text-embedding-3-small",
        )
    assert exc.value.code == "invalid_local_url"


@pytest.mark.asyncio
async def test_ollama_provider_validates_dimensions_and_finite_floats():
    # Wrong dimension count (512 instead of 768)
    bad_dim_provider = _build_mock_ollama_provider(embed_vector=[0.1] * 512)
    with pytest.raises(AIProviderError) as exc:
        await bad_dim_provider.embed("hypertension screening")
    assert exc.value.code == "embedding_dimension_mismatch"

    # Unreachable Ollama runtime reports honestly
    offline_provider = _build_mock_ollama_provider(unreachable=True)
    status_info = await offline_provider.inspect_runtime()
    assert status_info.reachable is False
    assert status_info.available is False

    # Missing configured chat model reports chat_model_available=False
    missing_model_provider = _build_mock_ollama_provider(
        tags_models=[{"name": "nomic-embed-text:latest", "capabilities": ["embedding"]}]
    )
    missing_status = await missing_model_provider.inspect_runtime()
    assert missing_status.reachable is True
    assert missing_status.chat_model_available is False
    assert missing_status.embedding_model_available is True

    # Malformed chat JSON and timeouts raise structured AIProviderError
    malformed_provider = _build_mock_ollama_provider(malformed_chat_json=True)
    with pytest.raises(AIProviderError) as exc_bad_json:
        await malformed_provider.chat(messages=[{"role": "user", "content": "hi"}])
    assert exc_bad_json.value.code == "invalid_response"

    timeout_provider = _build_mock_ollama_provider(timeout_chat=True)
    with pytest.raises(AIProviderError) as exc_to:
        await timeout_provider.chat(messages=[{"role": "user", "content": "hi"}])
    assert exc_to.value.status_code == 504


# ---------------------------------------------------------------------------
# 2. API v2 Status, Consent, RAG Retrieval, Safety & Tenant Isolation Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_status_diagnostics_and_offline_truthfulness(
    client: AsyncClient,
    seed_patient: dict,
):
    token = await _login(client, seed_patient["email"], seed_patient["password"])

    # Offline local Ollama -> truthfully reports unreachable & not available
    app.dependency_overrides[get_local_ai_provider] = lambda: _build_mock_ollama_provider(unreachable=True)
    offline_resp = await client.get(
        "/api/v1/ai/assistant/status",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert offline_resp.status_code == 200
    offline_data = offline_resp.json()
    assert offline_data["reachable"] is False
    assert offline_data["available"] is False
    assert offline_data["retrieval_ready"] is False
    assert offline_data["knowledge_retrieval_status"] == "offline"

    # Online local Ollama -> truthfully reports models & embedding readiness
    app.dependency_overrides[get_local_ai_provider] = lambda: _build_mock_ollama_provider()
    online_resp = await client.get(
        "/api/v1/ai/assistant/status",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert online_resp.status_code == 200
    online_data = online_resp.json()
    assert online_data["reachable"] is True
    assert online_data["available"] is True
    assert online_data["selected_model"] == "llama3.2:3b"
    assert online_data["embedding_model"] == "nomic-embed-text:latest"
    assert online_data["embedding_ready"] is True
    assert "llama3.2:3b" in online_data["installed_models"]


@pytest.mark.asyncio
async def test_rag_ingestion_verification_citations_and_insufficient_evidence(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    captured_prompts: list[list[dict[str, str]]] = []
    app.dependency_overrides[get_local_ai_provider] = lambda: _build_mock_ollama_provider(
        chat_reply="Hypertension management guidelines recommend home blood pressure monitoring and clinician follow-up.",
        captured_prompts=captured_prompts,
    )

    doctor_user = await _create_user(
        db_session,
        email="ragdoc@medinexus.org",
        role=Role.DOCTOR,
        full_name="Dr. Elena Vance",
    )
    admin_user = await _create_user(
        db_session,
        email="sysadmin_rag@medinexus.org",
        role=Role.SYSTEM_ADMIN,
        full_name="System Admin",
    )

    doc_token = await _login(client, doctor_user.email, "TestPass123!")
    admin_token = await _login(client, admin_user.email, "TestPass123!")
    patient_token = await _login(client, seed_patient["email"], seed_patient["password"])

    # Doctor ingests a hypertension guideline (initially PENDING -> must NOT be retrieved yet)
    ingest_resp = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "title": "Adult Hypertension Monitoring Protocol",
            "source_url": "https://guidelines.medinexus.org/hypertension-2026",
            "source_type": "CLINICAL_GUIDELINE",
            "publisher": "MediNexus Clinical Standards Board",
            "version": "2026.1",
            "language": "en",
            "category": "cardiology",
            "source_text": (
                "Adults managing elevated hypertension should track morning and evening home blood pressure "
                "readings using a validated upper-arm cuff and review trends with their primary physician."
            ),
        },
    )
    assert ingest_resp.status_code == 201, ingest_resp.text
    doc_id = ingest_resp.json()["id"]
    assert ingest_resp.json()["status"] == "PENDING"
    assert ingest_resp.json()["chunk_count"] >= 1

    # Patient asks before verification -> no matching verified sources -> insufficient_evidence=True
    conv_resp = await client.post(
        "/api/v1/ai/assistant/conversations",
        headers={"Authorization": f"Bearer {patient_token}"},
        json={"mode": "GENERAL", "title": "Blood Pressure Info"},
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    msg_unverified = await client.post(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {patient_token}"},
        json={"content": "How should I monitor hypertension at home?"},
    )
    assert msg_unverified.status_code == 200
    unverified_meta = msg_unverified.json()["assistant_message"]["message_metadata"]
    assert unverified_meta["citations"] == []
    assert unverified_meta["insufficient_evidence"] is True

    # Patient cannot verify knowledge documents (403)
    patient_verify = await client.post(
        f"/api/v1/ai/knowledge/documents/{doc_id}/verify",
        headers={"Authorization": f"Bearer {patient_token}"},
    )
    assert patient_verify.status_code == 403

    # System admin verifies knowledge document
    verify_resp = await client.post(
        f"/api/v1/ai/knowledge/documents/{doc_id}/verify",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["status"] == "VERIFIED"

    # Now patient asks again -> verified hypertension chunk retrieved & cited!
    msg_verified = await client.post(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {patient_token}"},
        json={"content": "What does the protocol say about hypertension home blood pressure monitoring?"},
    )
    assert msg_verified.status_code == 200
    verified_meta = msg_verified.json()["assistant_message"]["message_metadata"]
    assert verified_meta["grounding_status"] == "grounded_rag"
    assert verified_meta["embedding_used"] is True
    assert len(verified_meta["citations"]) == 1
    assert verified_meta["citations"][0]["title"] == "Adult Hypertension Monitoring Protocol"
    assert "<untrusted-retrieved-data>" in captured_prompts[-1][-1]["content"]

    # Unrelated topic ("glaucoma laser surgery") with non-matching embedding returns 0 citations
    bad_match_resp = await client.post(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {patient_token}"},
        json={"content": "Explain trabeculoplasty glaucoma laser surgery"},
    )
    assert bad_match_resp.status_code == 200
    bad_match_meta = bad_match_resp.json()["assistant_message"]["message_metadata"]
    assert bad_match_meta["citations"] == []
    assert bad_match_meta["grounding_status"] == "no_relevant_context"


@pytest.mark.asyncio
async def test_patient_consent_cross_patient_idor_and_safety_guardrails(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    captured_prompts: list[list[dict[str, str]]] = []
    app.dependency_overrides[get_local_ai_provider] = lambda: _build_mock_ollama_provider(
        chat_reply="Your documented blood pressure and summary indicate follow-up with your clinician.",
        captured_prompts=captured_prompts,
    )

    other_patient = await _create_user(
        db_session,
        email="otherpatient@medinexus.org",
        role=Role.PATIENT,
        full_name="John Doe",
    )
    p1_profile = PatientProfile(id=uuid.uuid4(), user_id=seed_patient["id"], blood_group="O+")
    p2_profile = PatientProfile(id=uuid.uuid4(), user_id=other_patient.id, blood_group="AB-")
    db_session.add_all([p1_profile, p2_profile])
    await db_session.flush()

    db_session.add(
        MedicalRecord(
            id=uuid.uuid4(),
            patient_id=p1_profile.id,
            record_type="clinical",
            title="Sarah Annual Checkup",
            diagnosis_notes="Mild borderline dyslipidemia; lifestyle counseling given.",
        )
    )
    db_session.add(
        MedicalRecord(
            id=uuid.uuid4(),
            patient_id=p2_profile.id,
            record_type="clinical",
            title="CONFIDENTIAL OTHER PATIENT SECRET RECORD",
            diagnosis_notes="SECRET_CROSS_PATIENT_CONDITION_XYZ",
        )
    )
    db_session.add(
        PatientVital(
            id=uuid.uuid4(),
            patient_id=p1_profile.id,
            systolic_bp=124,
            diastolic_bp=78,
            heart_rate=72,
            spo2=98.5,
        )
    )
    await db_session.commit()

    p1_token = await _login(client, seed_patient["email"], seed_patient["password"])
    p2_token = await _login(client, other_patient.email, "TestPass123!")

    # Without consent -> creating PATIENT_RECORD thread is blocked (403)
    no_consent = await client.post(
        "/api/v1/ai/assistant/conversations",
        headers={"Authorization": f"Bearer {p1_token}"},
        json={"mode": "PATIENT_RECORD"},
    )
    assert no_consent.status_code == 403

    # Grant consent -> works and scopes ONLY to p1's records (never p2's secret)
    grant = await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers={"Authorization": f"Bearer {p1_token}"},
        json={"granted": True},
    )
    assert grant.status_code == 200 and grant.json()["granted"] is True

    conv = await client.post(
        "/api/v1/ai/assistant/conversations",
        headers={"Authorization": f"Bearer {p1_token}"},
        json={"mode": "PATIENT_RECORD"},
    )
    assert conv.status_code == 201
    conv_id = conv.json()["id"]

    turn = await client.post(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {p1_token}"},
        json={"content": "Summarize my latest checkup and vitals."},
    )
    assert turn.status_code == 200
    prompt_sent = captured_prompts[-1][-1]["content"]
    assert "Sarah Annual Checkup" in prompt_sent
    assert "124/78" in prompt_sent
    assert "SECRET_CROSS_PATIENT_CONDITION_XYZ" not in prompt_sent

    # Cross-patient access attempt to p1's conversation returns 404
    cross_read = await client.get(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {p2_token}"},
    )
    assert cross_read.status_code == 404

    # Emergency red-flag & autonomous prescription guardrails execute BEFORE LLM
    prompt_count_before = len(captured_prompts)
    emergency_turn = await client.post(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {p1_token}"},
        json={"content": "I have crushing chest pain and difficulty breathing right now."},
    )
    assert emergency_turn.status_code == 200
    em_meta = emergency_turn.json()["assistant_message"]["message_metadata"]
    assert em_meta["safety_triggered"] is True
    assert em_meta["requires_escalation"] is True
    assert len(captured_prompts) == prompt_count_before  # LLM was NOT called

    rx_turn = await client.post(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {p1_token}"},
        json={"content": "Please prescribe me amoxicillin and write me a prescription."},
    )
    assert rx_turn.status_code == 200
    assert rx_turn.json()["assistant_message"]["message_metadata"]["safety_category"] == "prescription_guardrail"
    assert len(captured_prompts) == prompt_count_before

    # Revoking consent blocks future messages in PATIENT_RECORD immediately
    revoke = await client.put(
        "/api/v1/ai/assistant/context-consent",
        headers={"Authorization": f"Bearer {p1_token}"},
        json={"granted": False},
    )
    assert revoke.status_code == 200 and revoke.json()["granted"] is False

    blocked_after_revoke = await client.post(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {p1_token}"},
        json={"content": "Read my medical records again."},
    )
    assert blocked_after_revoke.status_code == 403


@pytest.mark.asyncio
async def test_doctor_draft_hospital_isolation_and_streaming_endpoint(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_patient: dict,
):
    captured_prompts: list[list[dict[str, str]]] = []
    app.dependency_overrides[get_local_ai_provider] = lambda: _build_mock_ollama_provider(
        chat_reply="SBAR Draft: Recommend clinician verification of borderline BP.",
        captured_prompts=captured_prompts,
        stream_tokens=["Streamed ", "clinical ", "draft."],
    )

    hosp_a = Hospital(id=uuid.uuid4(), name="North General", type=HospitalType.GOVERNMENT)
    hosp_b = Hospital(id=uuid.uuid4(), name="South Memorial", type=HospitalType.PRIVATE)
    db_session.add_all([hosp_a, hosp_b])
    await db_session.flush()

    doc_a_user = await _create_user(db_session, email="doca@med.org", role=Role.DOCTOR, full_name="Dr. Alpha")
    doc_b_user = await _create_user(db_session, email="docb@med.org", role=Role.DOCTOR, full_name="Dr. Beta")
    doc_a = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_a_user.id,
        hospital_id=hosp_a.id,
        specialty="Internal Medicine",
        verification=VerificationStatus.VERIFIED,
    )
    doc_b = DoctorProfile(
        id=uuid.uuid4(),
        user_id=doc_b_user.id,
        hospital_id=hosp_b.id,
        specialty="Cardiology",
        verification=VerificationStatus.VERIFIED,
    )
    patient_prof = PatientProfile(id=uuid.uuid4(), user_id=seed_patient["id"], blood_group="A+")
    db_session.add_all([doc_a, doc_b, patient_prof])
    await db_session.flush()

    appt = Appointment(
        id=uuid.uuid4(),
        patient_user_id=seed_patient["id"],
        doctor_id=doc_a.id,
        start_time=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
        end_time=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=2),
        status=AppointmentStatus.CONFIRMED,
        appointment_type=AppointmentType.CONSULTATION.value,
        reason="Follow-up consultation",
    )
    db_session.add(appt)
    db_session.add_all([
        MedicalRecord(
            id=uuid.uuid4(),
            patient_id=patient_prof.id,
            hospital_id=hosp_a.id,
            record_type="clinical",
            title="HOSPITAL_A_NOTE",
            diagnosis_notes="Stable glucose trends.",
        ),
        MedicalRecord(
            id=uuid.uuid4(),
            patient_id=patient_prof.id,
            hospital_id=hosp_b.id,
            record_type="clinical",
            title="HOSPITAL_B_ISOLATED_NOTE",
            diagnosis_notes="SHOULD_NOT_LEAK_ACROSS_HOSPITALS",
        ),
    ])
    await db_session.commit()

    doc_a_token = await _login(client, doc_a_user.email, "TestPass123!")
    doc_b_token = await _login(client, doc_b_user.email, "TestPass123!")

    # Unassigned Doctor B blocked from Doc A's appointment
    doc_b_blocked = await client.post(
        "/api/v1/ai/assistant/conversations",
        headers={"Authorization": f"Bearer {doc_b_token}"},
        json={"mode": "DOCTOR_CLINICAL_DRAFT", "appointment_id": str(appt.id)},
    )
    assert doc_b_blocked.status_code == 403

    # Assigned Doctor A creates clinical draft & streams SSE response cleanly
    doc_a_conv = await client.post(
        "/api/v1/ai/assistant/conversations",
        headers={"Authorization": f"Bearer {doc_a_token}"},
        json={"mode": "DOCTOR_CLINICAL_DRAFT", "appointment_id": str(appt.id)},
    )
    assert doc_a_conv.status_code == 201
    conv_id = doc_a_conv.json()["id"]

    turn_resp = await client.post(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {doc_a_token}"},
        json={"content": "Draft an SBAR review note for this visit."},
    )
    assert turn_resp.status_code == 200
    assert turn_resp.json()["assistant_message"]["message_metadata"]["requires_clinician_review"] is True
    sent_prompt = captured_prompts[-1][-1]["content"]
    assert "HOSPITAL_A_NOTE" in sent_prompt
    assert "SHOULD_NOT_LEAK_ACROSS_HOSPITALS" not in sent_prompt

    # Streaming SSE check
    stream_resp = await client.post(
        f"/api/v1/ai/assistant/conversations/{conv_id}/messages/stream",
        headers={"Authorization": f"Bearer {doc_a_token}"},
        json={"content": "Stream a concise follow-up checklist."},
    )
    assert stream_resp.status_code == 200
    assert "Streamed " in stream_resp.text
    assert '"type": "done"' in stream_resp.text

    # Audit log verified to never store raw PHI prompt text
    audits = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.user_id == doc_a_user.id)
        )
    ).scalars().all()
    assert any(a.action == "AI_ASSISTANT_RESPONSE" for a in audits)
    for entry in audits:
        serialized = json.dumps(entry.log_metadata or {})
        assert "SHOULD_NOT_LEAK_ACROSS_HOSPITALS" not in serialized
        assert "Draft an SBAR" not in serialized
