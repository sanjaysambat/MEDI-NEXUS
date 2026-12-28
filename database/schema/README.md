# Schema Notes

This folder is the project workspace for database design artifacts and declarative schema documentation.

It is intentionally kept separate from the application runtime so the backend can evolve without losing the database design context.

## Current state

- The backend already contains SQLAlchemy models and Alembic metadata.
- Future schema work should be added here as design notes before implementing migrations.
- Keep all DDL and schema changes versioned through Alembic.
