# AI medical information assistant

The assistant is an authenticated information and decision-support feature, not an autonomous clinician. It does not diagnose or prescribe. Emergency and prescription-safety rules run locally before any model request. User-provided and retrieved content is passed as untrusted data, separate from system instructions.

## Local model configuration

The only supported inference adapter is local Ollama. It is disabled by default; there are no hosted model calls or mock medical answers.

1. Install Ollama and pull a chat model and an embedding model locally.
2. Set `AI_PROVIDER=ollama`, `AI_CHAT_MODEL` and `AI_EMBEDDING_MODEL`.
3. Keep `AI_OLLAMA_BASE_URL` on loopback. The backend rejects non-loopback hosts.
4. The embedding model must return 768-dimensional vectors.
5. Run the Alembic migration. PostgreSQL deployments install the `vector` extension and create a cosine HNSW index; SQLite uses JSON vectors for test/development only.

If a local model is missing or unreachable, non-safety requests fail with HTTP 503 and no generated answer is returned. The provider status endpoint reports configuration and reachability, not clinical quality.

## Conversations, roles, and patient context

- `PATIENT` and `DOCTOR` accounts may create private assistant conversations.
- Patients can request general information without patient data. Record, lab, and medication modes require the patient to grant `AI_PATIENT_CONTEXT` consent in the assistant UI.
- A doctor clinical-draft conversation requires an appointment belonging to that doctor and active patient consent. The backend derives the patient from the appointment; clients cannot submit a patient identifier.
- Record context is assembled only for the requested mode from the existing patient, medical-record, laboratory, prescription, and telemedicine tables. It is not copied into a vector index.
- Chats may be archived or deleted. Audit logs record actions and mode identifiers, not message bodies.

## Trusted knowledge and retrieval

System administrators can submit trusted source metadata and text at `POST /api/v1/ai/knowledge/documents`. The source is chunked by headings and paragraph boundaries, embedded locally, and held as `PENDING`. A system administrator must explicitly verify it using `POST /api/v1/ai/knowledge/documents/{id}/verify` before retrieval can use it. Only verified, effective, non-expired documents are retrieved.

PostgreSQL uses pgvector cosine search plus keyword candidate matching and combined reranking. Results are limited to five chunks, and citations are built from the actual indexed source metadata. SQLite tests use exact in-process cosine scoring. Do not ingest patient documents or unreviewed web content into the shared medical-knowledge collection.

The knowledge ingestion API accepts text and metadata; public web crawling is not implemented. A separate authenticated medical-document vault now accepts PDF, PNG, JPEG, TIFF, and UTF-8 text files and processes them through a database-backed worker. Document uploads are not automatically added to the shared knowledge collection or attached to assistant conversations. The system does not supply an initial medical corpus; no citations are available until trusted sources are indexed and verified.

## Safety and limitations

- Emergency keyword detection returns immediate urgent-care guidance without calling a model; it cannot recognize every emergency.
- Prescription/dose changes and diagnosis/treatment requests are refused with professional-care guidance.
- A clinical draft is labeled as AI-generated and requiring clinician review. It is not saved as an official medical record.
- The assistant returns completed responses only; streaming, regeneration, and cancellation are not implemented.
- Record summaries are bounded to recent matching data. Uploaded documents are processed in the separate Medical Documents workflow and are not available to chat as attachments.
- Lab values, units, reference ranges, medication records, and appointment notes are included only if present in the database.

## API

- `GET /api/v1/ai/assistant/status`
- `GET|POST /api/v1/ai/assistant/conversations`
- `GET|PATCH|DELETE /api/v1/ai/assistant/conversations/{id}`
- `POST /api/v1/ai/assistant/conversations/{id}/archive`
- `GET|POST /api/v1/ai/assistant/conversations/{id}/messages`
- `GET|PUT /api/v1/ai/assistant/context-consent`
- `POST /api/v1/ai/knowledge/documents`
- `POST /api/v1/ai/knowledge/documents/{id}/verify`

All endpoints require the existing bearer-token authentication. Backend role, ownership, consent, and appointment checks are authoritative.

## Medical document OCR

See [medical-ai-documents.md](./medical-ai-documents.md) for vault setup, processing status, worker startup, and the separate OCR/review endpoints.

## Verification

Run backend tests from a disposable working directory because `tests/conftest.py` recreates its configured SQLite schema. Run the frontend lint, typecheck, and build from `frontend/`. A real Ollama model and reviewed medical source corpus are required for end-to-end clinical knowledge generation.
