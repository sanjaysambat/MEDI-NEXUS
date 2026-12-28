# Step 8 migration notes
- Generate with `alembic revision --autogenerate -m "step8 hospitals"` and REVIEW: never drop/alter existing data.
- If `hospitals` already exists (Step 7 FK), convert the `Hospital` model into add-column ops only.
- Reuse Step 7: appointments.hospital_id, doctors.hospital_id stay as-is; `doctor_affiliations` adds multi-facility support.
- Booking uses Step 7 only: GET /doctors/{id}/availability then POST /appointments (no second engine).
- Wire a real MapProvider (Google/Mapbox/OSM) into map_service.MapService; keys server-side only.
- Mount: app.include_router(hospitals.router.router, prefix="/api")
- Not included yet: frontend (finder, tabs, map), reviews endpoints, hours/facilities/services admin CRUD, caching.
