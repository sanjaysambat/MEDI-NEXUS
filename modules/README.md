# Standalone feature modules

The root `backend/` and `frontend/` directories contain the active MediNexus
application and keep their existing layered architecture. Separately developed
feature packages live here so they are not mixed with application infrastructure.

```text
modules/
├── appointments/   # appointment booking and availability package
├── hospitals/      # hospital directory and map helpers
├── laboratories/   # laboratory orders and results package
└── pharmacy/       # Step 10 backend, frontend, migration, and tests
```

## Boundaries

- Each directory is a domain package. Keep its models, routes, services, and
  focused tests together rather than adding them to unrelated root folders.
- `laboratories` reuses map helpers from `modules.hospitals`.
- The main application's `backend/app/` and `frontend/src/` paths are unchanged.
- Grouping these packages does not mount their routers or claim they are
  integrated with the active application. Follow each module's notes and
  integration adapters before enabling its routes or migrations.
- Put shared project data and database documentation in the existing `database/`
  directory; do not create a second database or storage system inside a module.

## Module-specific notes

- `appointments/` contains adapter imports for authentication, audit, and
  notifications. Wire them to the active application's dependency paths before
  mounting its router.
- `hospitals/MIGRATION_NOTES.md` records its integration assumptions.
- `laboratories/NOTES.md` records its vault, consent, and schema dependencies.
- `pharmacy/README.md` contains the Step 10 integration checklist and limitations.
