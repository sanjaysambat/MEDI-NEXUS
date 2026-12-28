# Medical document OCR, report intelligence, and imaging

This is a workflow layer integrated with the existing `MedicalDocument` model, authentication, audit log, notifications, appointments, and AI patient-context consent. It does not create a second patient/document identity system, replace clinical records, or issue medical decisions.

## Private vault configuration

- Originals are encrypted with Fernet before being written outside the web root. The default directory is `%LOCALAPPDATA%\MediNexus\medical-documents` on Windows and `~/.local/share/medinexus/medical-documents` elsewhere. Configure `MEDICAL_DOCUMENT_STORAGE_PATH` to an appropriately protected local directory when deploying.
- `MEDICAL_DOCUMENT_ENCRYPTION_KEY` is required. Generate a key with `Fernet.generate_key()` and keep it in a secret manager or protected environment variable; never commit it. The same key protects OCR text, page data, extracted entity values, review notes, and modifications. Securely back up the key. Key rotation needs a deliberate re-encryption process.
- Do not place the vault in OneDrive, a web-served directory, or a shared folder. Restrict filesystem ACLs and enable database encryption at rest and encrypted backups.
- Uploads are limited to 10 MB and PDF, PNG, JPEG, TIFF, and UTF-8 text. MIME is checked against file signatures; the original is retained and downloads are served only after backend authorization. DOCX, archives, DICOM, and other formats are rejected.

## Local processing setup

Install the Tesseract executable separately and ensure `TESSERACT_CMD` resolves to it. The Python wrapper alone is not an OCR engine. Scanned pages fail closed when the executable is missing; text in PDFs can still be extracted locally with PDFium. Page count is limited to 25 and each page is bounded during extraction. Text and image preprocessing never overwrites the encrypted original.

Run the worker from `backend/` as a separate process:

```text
python -m app.workers.medical_ai
```

The worker claims database jobs, enforces idempotency, records safe status/error codes, and uses a lease so work can be recovered after a process crash. It sends generic in-app notifications; names, extracted values, and document text are not included. Failed jobs can be retried by the patient after resolving the cause.

## Workflow and clinical boundaries

1. A patient uploads a document into their private vault.
2. The patient grants the existing `AI_PATIENT_CONTEXT` consent before requesting OCR or image processing. Withdrawal prevents new jobs and clinician access requiring that consent.
3. OCR is queued, never performed in the request handler. The result includes page-level text, confidence when returned by the engine, and word boxes when available.
4. Deterministic extraction stores only explicitly labeled or delimited candidate laboratory/prescription fields, with source page/excerpt and `UNVERIFIED` status. Classification can be `UNKNOWN`.
5. A verified doctor may access the document only when a supported appointment relationship exists and current patient context consent is granted. The doctor must compare fields with the original before recording a review.
6. Doctor review records acceptance, rejection, or modifications, but does not write into laboratory results, prescriptions, diagnoses, pharmacy orders, or official medical records.

No local imaging inference model is bundled or configured. `MEDICAL_IMAGING_PROVIDER=disabled` reports unavailable and does not generate an interpretation. The imaging interface is intentionally fail-closed until a validated, reviewed local model and compatible deployment are supplied.

AI-generated summaries and diagnostic interpretations are not currently produced by the OCR workflow. No live insurer, laboratory, pharmacy, or radiology integration is implied.

## API

All endpoints use `/api/v1` and the existing bearer authentication.

- `GET /medical-ai/status` reports configuration availability without exposing secrets.
- `POST /medical-ai/documents` uploads a private document; `GET /medical-ai/documents` lists only the current patient's documents.
- `POST /medical-ai/documents/{id}/process` queues OCR and requires an `Idempotency-Key` header.
- `POST /medical-ai/images/{id}/analyze` queues imaging analysis and reports model unavailability through job status.
- `GET /medical-ai/jobs/{id}`, `POST /medical-ai/jobs/{id}/retry` expose authorized job status and patient retries.
- `GET /medical-ai/documents/{id}/ocr`, `GET /medical-ai/documents/{id}/result`, and `GET /medical-ai/documents/{id}/download` return authorized data.
- `GET /medical-ai/reviews/pending` and `POST /medical-ai/results/{id}/review` are limited to verified doctors with an eligible appointment and current patient consent.

Sensitive OCR text and extracted values are encrypted in the database using the configured vault key. Audit events record document/job/result identifiers and safe metadata, not file contents. Access to originals is audited.

## Current implementation limits

- OCR languages follow the configured Tesseract language pack (`OCR_LANGUAGE`, default `eng`). Missing language packs are processing errors, not silently substituted.
- Scanned image and PDF OCR requires a working local Tesseract binary. No remote OCR service is called.
- Text extraction from PDFs uses PDFium and does not claim optical character recognition for embedded text.
- No automated diagnosis, triage, reference-range interpretation, prescription creation, verified lab-result writing, DICOM parsing, or imaging model exists.
- The worker must run independently; API responses only indicate that work was queued.
