# Step 9 notes
- Migration: `alembic revision --autogenerate -m "step9 lab"`; review; additive only. Needs `documents`, `medical_records`, `appointments`, `doctors`, `hospitals` tables from Steps 6-8.
- Replace placeholder imports in service.py/router.py: audit_log, notify_user, doctor_has_access (consent), store_document / open_document_stream / user_can_read_document (Step 6 vault), create_record_from_lab_result (Step 6 timeline).
- Add a "lab" role/permission using your existing role system; lab_staff scopes staff to their lab.
- Mount: app.include_router(laboratories.router.router, prefix="/api")
- OCR/AI: write extracted values as ResultParameter(source=AI_EXTRACTED, verified_by_user_id=NULL); UI must show "AI extracted - requires verification"; only LAB_CONFIRMED or human-verified values go to the timeline.
- No reference ranges or flags are ever generated here; they come from the lab or stay null.
- Not included: frontend (finder, order wizard, report viewer, dashboards), doctor-initiated orders (needs your consult workflow), reminders, caching, test-catalog admin CRUD.
