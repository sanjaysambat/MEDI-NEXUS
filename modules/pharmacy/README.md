# MediNexus AI — Step 10: Pharmacy + Medication Management

Additive module. Nothing existing is deleted or rewritten; no DB reset.

## IMPORTANT: this was generated without access to your repository
I could not inspect your existing code, so this is built as a drop-in module with ONE adapter file.
Do the "Inspect → Reuse" part yourself using the checklist below.

## 1. Copy in
- `backend/app/modules/pharmacy/`  → your backend `app/modules/`
- `backend/alembic/versions/step10_pharmacy_medication.py` → your alembic versions dir
- `backend/tests/test_pharmacy.py` → your tests dir
- `frontend/src/features/pharmacy/` → your frontend `src/features/`

## 2. Adapt `integration.py` (the only coupling point)
- `Base`, `get_db`, `get_current_user`: fix import paths if they differ.
- Table names: `USERS_TABLE`, `HOSPITALS_TABLE`, `MEDICAL_RECORDS_TABLE`, `DOCUMENTS_TABLE` (Step 6 vault).
- Roles are read from `user.role` (`patient|doctor|pharmacy|admin`). Change `role_of` if different.
- Register hooks at app startup (otherwise they only log):
  ```python
  from app.modules.pharmacy import integration as hub
  hub.configure(
      audit=my_audit_fn,                 # existing audit system
      notify=my_notify_fn,               # existing notifications
      timeline=my_timeline_fn,           # Step 6 Medical Timeline
      doctor_can_prescribe=my_check,     # e.g. doctor has an appointment/relationship with patient
      resolve_patient_id=my_resolver,    # if patient id != user id
  )
  ```
  `doctor_can_prescribe` is **deny-by-default** until configured.
- If a prescription model already exists, do NOT keep `Prescription` in `models.py`: point it at the existing model/table and adjust `service.py`.

## 3. Migrate and mount
1. Set `down_revision` in the migration to your current head, then `alembic upgrade head`.
   It only creates: `pharmacies, medicines, pharmacy_inventory, prescriptions, medication_reminders`.
2. `app.include_router(pharmacy_router, prefix="/api")`
3. Schedule `service.expire_due_prescriptions(db)` daily (ACTIVE past `end_date` → EXPIRED; the only automatic status change).
4. Add routes for `PharmacyFinder`, `MyMedications`, `PharmacyDashboard` and drop `MedicationSummaryCard` into the patient dashboard; swap `api.js`'s `request` for your API client.

## 4. API (all under /api)
`GET /pharmacies` (q, location, hospital_id, pharmacy_type, verified, delivery, medicine_id, medicine, lat/lng/radius_km, page) · `GET|PATCH /pharmacies/{id}` · `GET /pharmacies/{id}/inventory` · `PUT /pharmacies/{id}/inventory/{medicine_id}` ·
`GET /medicines` · `GET /medicines/autocomplete` · `GET /medicines/{id}` · `POST /medicines` ·
`GET|POST /prescriptions` · `GET /prescriptions/{id}` · `PATCH /prescriptions/{id}/status` ·
`GET /medications` (bucket=current|previous|completed|archived) · `GET /medications/summary` · `GET /medications/{id}` · `PATCH /medications/{id}/archive` ·
`GET|POST /medication-reminders` · `PATCH|DELETE /medication-reminders/{id}`

## 5. Safety/design decisions
- No prescribing logic, no dosage changes, no AI-generated clinical content. Only clinician-entered data is shown.
- Patients see Available / Limited Availability / Currently Unavailable only; quantities/batch/expiry only for the owning pharmacy (and admin).
- Prescriptions: patient (own), prescribing doctor, assigned pharmacy owner. Admins get no clinical content. Cross-user access returns 404.
- Reminders: only for ACTIVE prescriptions, capped at `times_per_day`; cancelled/completed prescriptions deactivate reminders.
- Notification payloads carry only IDs — no medication names.
- Audit actions: PRESCRIPTION_CREATED/VIEWED/UPDATED, MEDICATION_VIEWED/UPDATED, INVENTORY_UPDATED, PHARMACY_PROFILE_UPDATED.
- Search is server-side, paginated (max 50), LIKE wildcards escaped, indexed columns, 30s autocomplete cache.

## 6. Known limitations
- `open_now` is returned per pharmacy but is not a filter (hours live in JSON; filtering would break pagination).
- Distance uses a bounding box + approximate ordering in SQL, exact haversine in the response.
- Reminder delivery (the scheduler that fires `MEDICATION_REMINDER`) must be wired to your existing notification worker; this module stores the schedule.
- Order/request workflow for pharmacies is not included (spec said "where supported").
- Tests were written but NOT executed in my environment (no package install access). Run:
  `pytest backend/tests/test_pharmacy.py`, then your `npm run lint && npm run build` and backend lint/type checks, and regression-test Steps 1–9.
