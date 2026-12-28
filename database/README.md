# MediNexus AI Database

This directory documents the PostgreSQL setup and the runtime database conventions used by the FastAPI backend.

## PostgreSQL setup

1. Copy the example environment:
   ```bash
   cp backend/.env.example backend/.env
   ```
2. Update the local connection values for the `medinexus` database.
3. Start PostgreSQL locally or with Docker:
   ```bash
   cd backend
   docker compose up -d db
   ```
4. Verify the container is healthy:
   ```bash
   docker compose ps
   ```

## Database creation

```sql
CREATE DATABASE medinexus;
```

## Environment variables

Use the values in `backend/.env`:

- `DATABASE_URL`
- `DB_HOST`
- `DB_PORT`
- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`
- `JWT_SECRET`
- `JWT_REFRESH_SECRET`

## Migration commands

From the backend directory:

```bash
alembic revision --autogenerate -m "initial medinexus schema"
alembic upgrade head
alembic downgrade -1
```

## Seed commands

The seed script creates safe demo records without using real patient data:

```bash
cd backend
python -m app.seed
```

## Health checks

- `GET /health`
- `GET /health/db`
- Swagger UI: `http://127.0.0.1:8000/docs`

## Troubleshooting

- If PostgreSQL is unavailable, verify Docker is running and the `db` service is healthy.
- If Alembic fails, check the database URL and credentials in `.env`.
- If the backend reports a DB problem, ensure the database exists and the user has access.

## Backup and restore basics

```bash
pg_dump -U postgres -d medinexus > medinexus_backup.sql
psql -U postgres -d medinexus < medinexus_backup.sql
```
