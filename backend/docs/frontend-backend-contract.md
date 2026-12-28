# Frontend ↔ Backend contract (phases 1–6)

All responses: `{ success, data, message }` (lists add `meta: {page, limit, total}`); errors: `{ success:false, error:{code,message,details?} }`. JSON keys are camelCase. Base URL: `NEXT_PUBLIC_API_URL` (e.g. `http://localhost:8000/api/v1`... note routes below are relative to `/api/v1`).

| Frontend page / service | Endpoint | Auth | Role |
|---|---|---|---|
| Signup (`auth.service`) | `POST /auth/register` `{fullName,email,password,phone?,role: PATIENT\|DOCTOR}` | none | public (other roles are admin-provisioned) |
| Login | `POST /auth/login` `{email,password}` → `{accessToken,refreshToken,user}` | none | any |
| Token refresh | `POST /auth/refresh` `{refreshToken}` (rotates) | none | any |
| Logout | `POST /auth/logout` `{refreshToken}` | none | any |
| Patient settings | `GET/PUT /patients/me` | Bearer | PATIENT |
| Find Doctor (`doctor.service`) | `GET /doctors?page&limit&search&specialty` → `Doctor[]` | none | public |
| Doctor profile | `GET /doctors/{id}` | none | public |
| Doctor settings | `PUT /doctors/profile` | Bearer | DOCTOR (cannot set verification) |
| Admin verify doctor | `POST /doctors/{id}/verify?approve=` | Bearer | SYSTEM_ADMIN |
| Hospital finder (`hospital.service`) | `GET /hospitals?search&emergency&lat&lng` | none | public |
| Hospital admin | `POST /hospitals`, `PUT /hospitals/{id}` | Bearer | SYSTEM_ADMIN, HOSPITAL_ADMIN (own only) |
| Book appointment (`appointment.service`) | `POST /appointments` `{doctorId,startTime,reason?}` | Bearer | PATIENT |
| Dashboard / lists | `GET /appointments` | Bearer | PATIENT, DOCTOR (own), SYSTEM_ADMIN |
| Cancel / confirm / complete | `PATCH /appointments/{id}` `{status}`, `DELETE /appointments/{id}` | Bearer | owner patient (cancel only), doctor (own) |

## Known differences from the current mock types
- `Doctor.nextSlot` is `string | null` (list endpoint returns `null`; availability endpoint is a later phase). `Doctor.id` is a UUID string.
- `Hospital.type` is `"GOVERNMENT" | "PRIVATE"` (mock used `"Government" | "Private"`); `distanceKm` is `number | null`, only filled when `lat`/`lng` are sent.
- `Appointment.status` is `PENDING | CONFIRMED | CANCELLED | COMPLETED | NO_SHOW | RESCHEDULED`.
- Appointment times are UTC; `date` is `YYYY-MM-DD`, `time` is `HH:MM` (UTC).
