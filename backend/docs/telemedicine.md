# Telemedicine and secure communication

This module extends the active appointment, user, audit, and notification systems.
It does not create another identity, appointment, document-storage, or notification
service.

## Current capabilities and boundaries

- Telemedicine sessions reference the existing `appointments` rows and can only be
  created by the assigned patient or doctor for a verified doctor whose profile
  lists video/telemedicine consultation.
- Appointment times remain the source of truth. Session listing synchronizes its
  schedule and invalidates access after cancellation, no-show, completion without
  a connected session, or expiration.
- A conversation is unique to a telemedicine appointment. Only the patient and
  assigned doctor can read or send text messages. Messages are cursor-paginated,
  use client message IDs for retry deduplication, and notify the recipient without
  putting message content in the notification.
- Clinician-authored consultation notes are separately permissioned and audited.
- The frontend refreshes message/session state over authenticated HTTP polling.

No video provider, WebSocket service, or active Secure Document Vault API is
configured in this repository. Consequently:

- The provider interface intentionally rejects room creation and join-token
  requests; no fake room, media connection, or join URL is produced.
- File attachments are unavailable; this feature adds no storage or public file
  URLs.
- Polling is not a WebSocket/realtime transport and the UI identifies it as such.
- Consultation notes remain in `telemedicine_clinical_notes`. The current
  `medical_records` table uses legacy patient/doctor profile IDs that are not the
  active `patient_profiles`/`doctor_profiles` IDs. The note workflow therefore
  does not write a mismatched or duplicate medical-record row.
- Prescription and laboratory integrations remain in their existing modules;
  no second prescription or lab-result store is created here.

## Session lifecycle

Sessions are created idempotently for the same appointment and start as
`SCHEDULED`. They become `WAITING` within 15 minutes of the existing appointment
time. Cancellation invalidates the session; a passed appointment window or a
completed appointment without an actual media start expires it. Join, leave, and
end endpoints do not claim success when no video provider is available.

All persisted timestamps follow the backend's naive-UTC database convention and
are returned as UTC-aware ISO timestamps. Clients format those timestamps in the
current user's locale.

## API

Authenticated routes are registered under `/api/v1`:

- `GET /telemedicine/provider-status`
- `GET /telemedicine/appointments`
- `POST /telemedicine/sessions`
- `GET /telemedicine/my-sessions`
- `GET /telemedicine/sessions/{session_id}`
- `POST /telemedicine/sessions/{session_id}/join`
- `POST /telemedicine/sessions/{session_id}/leave`
- `POST /telemedicine/sessions/{session_id}/end`
- `GET|PUT /telemedicine/sessions/{session_id}/clinical-note`
- `GET|POST /conversations`
- `GET /conversations/{conversation_id}`
- `GET|POST /conversations/{conversation_id}/messages`
- `POST /conversations/{conversation_id}/read`

Message history accepts `before` and a bounded `limit` (maximum 100). Message
creation requires a client-generated UUID as `clientMessageId`.

## Data and migration

Migration `0006_telemedicine_secure_communication` is additive. It creates
appointment-linked sessions, clinician note rows, conversations, participants,
and text messages with foreign keys, idempotency uniqueness, and query indexes.
It does not alter or drop existing application data.

## Provider integration

Bind a real compliant provider by implementing `TelemedicineProvider` in
`app/services/telemedicine_provider.py` and returning the configured adapter
from `get_telemedicine_provider()`. Keep provider credentials server-side. Do
not enable join routes until the adapter creates rooms, issues short-lived
participant-scoped tokens, validates provider sessions, and ends rooms. A real
provider integration also needs vendor-specific consent/privacy review and
deployment secrets.

## Validation

From a disposable working directory, run:

```powershell
python -m pytest C:\path\to\medinexus-ai\backend\tests\test_telemedicine.py -q
python -m alembic -c C:\path\to\medinexus-ai\backend\alembic.ini upgrade head
```

Run Alembic with `DATABASE_URL` pointed at a disposable database. Do not run
tests against a development or production database; the test fixture rebuilds
its configured schema.
