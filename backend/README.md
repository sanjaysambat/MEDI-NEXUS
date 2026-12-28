# MediNexus AI — Backend (phases 1–6)

FastAPI · SQLAlchemy 2 (async) · PostgreSQL · Alembic · Argon2 · JWT. Layering: Router → Service → Repository → DB.

## Setup
```
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # fill DATABASE_URL, JWT_SECRET, JWT_REFRESH_SECRET (>= 32 chars each)
alembic upgrade head
uvicorn main:app --reload --port 8000
```
Docs: http://localhost:8000/docs · Health: `/health`, `/health/db`, `/health/redis`

## Tests
`pytest` (uses a throwaway SQLite file; no real data).

## Docker
Add `POSTGRES_USER` / `POSTGRES_PASSWORD` and a matching `DATABASE_URL` to `.env`, then `docker compose up --build`.

## Not built yet
Medical records/files, labs, prescriptions, pharmacy, insurance, government, emergency, notifications/WebSocket, AI/RAG/OCR/X-ray, analytics, audit log, consent, email verification & password reset, Redis rate limiting, CI/CD. See `docs/frontend-backend-contract.md`.
