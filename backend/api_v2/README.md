# MediNexus AI - Backend API v2

A clean, modern, isolated FastAPI backend foundation for MediNexus AI.

## Architectural Overview

- **Runtime:** Python 3.12+
- **Framework:** FastAPI
- **ASGI Server:** Uvicorn (standard)
- **Settings & Validation:** Pydantic v2 + Pydantic Settings
- **ORM & Database Driver:** SQLAlchemy 2.0 (Async) + asyncpg (PostgreSQL)
- **Security & Authentication:** Argon2id password hashing + PyJWT Bearer authentication
- **RBAC:** Multi-role dependency system (`PATIENT`, `DOCTOR`, `LAB_ADMIN`, `PHARMACY_ADMIN`, `HOSPITAL_ADMIN`, `SYSTEM_ADMIN`)
- **Documentation:** Interactive OpenAPI (Swagger UI with Bearer Auth) & ReDoc

## Directory Structure

```text
backend/api_v2/
├── app/
│   ├── __init__.py
│   ├── main.py          # Application entry point, CORS, root/health endpoints
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py    # Pydantic BaseSettings management (no hardcoded secrets)
│   │   ├── dependencies.py # get_current_user, require_roles RBAC dependencies
│   │   └── security.py  # Argon2id hashing & PyJWT token utilities
│   │
│   ├── db/
│   │   ├── __init__.py
│   │   ├── session.py   # Async SQLAlchemy engine & AsyncSessionLocal
│   │   └── base.py      # DeclarativeBase, IdMixin, TimestampMixin
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── patient.py   # PatientProfile (patient_profiles table)
│   │   └── user.py      # User, Role, RefreshToken, RoleCatalog, UserRoleAssociation
│   │
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── auth.py      # RegisterRequest, LoginRequest, TokenResponse, UserProfileResponse
│   │   └── patient.py   # PatientProfileCreate, PatientProfileUpdate, PatientProfileResponse
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth.py      # AuthService (login, refresh, timing protection, lockout)
│   │   └── patient.py   # PatientService (profile lifecycle, clinical lookups, IDOR prevention)
│   │
│   └── api/
│       ├── __init__.py
│       └── v1/
│           ├── __init__.py
│           ├── auth.py   # /api/v1/auth router (login, register, refresh, me, profile, change-password)
│           ├── patients.py # /api/v1/patients router (profile CRUD & doctor clinical read)
│           └── router.py # /api/v1 router mounting point
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py      # Isolated in-memory async SQLite fixtures & seed users
│   ├── test_auth.py     # 17 authentication & RBAC unit/integration tests
│   ├── test_main.py     # 7 system & OpenAPI endpoint tests
│   ├── test_patient.py  # 24 patient domain API & RBAC tests
│   └── test_profile_registration.py # 18 registration & profile management tests
│
├── requirements.txt     # Locked production/testing dependencies
├── .env.example         # Variable template with zero hardcoded secrets
└── README.md            # Architecture & operational instructions
```

## API v2 Endpoints

### Authentication & Profile (`/api/v1/auth`)

| Method | Endpoint | Description | Role Required |
| :--- | :--- | :--- | :---: |
| `POST` | `/api/v1/auth/register` | Register new patient or doctor account | Public |
| `POST` | `/api/v1/auth/login` | Email/password login returning token pair | Public |
| `POST` | `/api/v1/auth/refresh` | Rotate refresh token for a fresh token pair | Public |
| `GET` | `/api/v1/auth/me` | Fetch active user identity and roles | Any Authenticated |
| `GET` | `/api/v1/auth/profile` | Detailed authenticated user profile inspection | Any Authenticated |
| `PATCH` | `/api/v1/auth/profile` | Update safe self-editable fields (`full_name`, `phone`) | Any Authenticated |
| `POST` | `/api/v1/auth/change-password` | Update password and invalidate active refresh tokens | Any Authenticated |
| `GET` | `/api/v1/auth/protected-test` | Development test endpoint verifying authorization | Any Authenticated |

### Patient Domain (`/api/v1/patients`)

| Method | Endpoint | Description | Role Required |
| :--- | :--- | :--- | :---: |
| `POST` | `/api/v1/patients/profile` | Create patient profile for authenticated patient | `PATIENT` |
| `GET` | `/api/v1/patients/profile` | Retrieve own patient profile | `PATIENT` |
| `PATCH` | `/api/v1/patients/profile` | Update permitted self-editable demographic fields | `PATIENT` |
| `GET` | `/api/v1/patients/{patient_id}` | Clinical read access to patient profile by ID | `DOCTOR` |

## Setup & Running

### 1. Environment Configuration

Copy `.env.example` to `.env` and configure your credentials:

```bash
cp .env.example .env
```

### 2. Dependency Installation

```bash
pip install -r requirements.txt
```

### 3. Start Development Server

Run from the `backend/api_v2` directory:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 4. Interactive API Documentation

- **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **OpenAPI Schema:** [http://localhost:8000/openapi.json](http://localhost:8000/openapi.json)

### 5. Running Tests

Run the complete test suite from `backend/api_v2`:

```bash
pytest -v
```
