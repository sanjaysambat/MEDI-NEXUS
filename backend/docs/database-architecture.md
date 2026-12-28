# Database architecture

Frontend
↓
FastAPI
↓
Service layer
↓
Repository layer
↓
SQLAlchemy ORM
↓
PostgreSQL

The backend keeps the database layer centralized through the application core and uses async sessions and dependency injection. This design preserves clean transaction boundaries and keeps the application logic separate from direct database details.

## Components

- Frontend: React/Next.js client requests.
- FastAPI: exposes the HTTP layer and routing.
- Service layer: business rules and orchestrations.
- Repository layer: data access patterns for the relevant entities.
- SQLAlchemy ORM: schema definition, async sessions, and query execution.
- PostgreSQL: durable relational storage for healthcare data.

## Design principles

- Use environment-based configuration.
- Keep secrets out of the source tree.
- Use async SQLAlchemy sessions for request-bound data access.
- Prefer explicit transactions for critical workflows.
- Use Alembic for all schema changes.
- Avoid storing binary files in PostgreSQL. The approved initial medical vault stores encrypted file payloads outside the web root, with generated opaque storage keys and metadata in the database. Downloads require authenticated, owner/appointment-scoped API access; no static or public file URLs are created.
- Configure the vault outside OneDrive, web roots, and shared folders. The default uses the per-user local application-data directory on Windows or the user's local share directory on other platforms. Restrict filesystem access using platform ACLs. Database operators must enable encryption at rest and protect backups.
- The Fernet encryption key is required for both original files and extracted OCR/report text. Keep it in a secrets manager or protected environment configuration, restrict access, and back it up securely: losing it makes the encrypted documents and extracted text unreadable. Key rotation requires a planned re-encryption procedure.
- Medical AI processing uses a database-backed, idempotent queue and a separately run worker. Do not process document contents in API request handlers. Failed jobs can be retried without duplicating result rows.
