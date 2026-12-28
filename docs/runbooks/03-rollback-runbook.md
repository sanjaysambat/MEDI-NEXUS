# Runbook 03 – Production Rollback Procedure

**Scope:** Rapid containment and restoration when a release introduces auth failures, clinical workflow errors, or schema regressions.

## 1. Traffic & Application Container Rollback
1. Shift reverse-proxy/ingress weight back to previous known-good container SHA tags (`medinexus-api-v2:<prev_sha>` and `medinexus-frontend:<prev_sha>`), or temporarily route ingress to a static maintenance page.
2. Verify `/health/live` and `/health/ready` pass on the rolled-back instances.
3. Confirm BFF cookie login (`/api/auth/login`), token refresh (`/api/auth/refresh`), and patient document downloads succeed.

## 2. Database Schema Rollback Decision Matrix
- **Case A: Zero schema-breaking writes since upgrade & additive migration failed forward checks:**
  ```bash
  cd backend
  alembic downgrade <previous_verified_revision>
  ```
  *(Note: `0018` downgrade blocks automatically if users hold `NURSE`/`PARAMEDIC`/`RADIOLOGIST`/`HR_ADMIN`/`QUALITY_ADMIN` roles to protect referential integrity.)*
- **Case B: Post-upgrade clinical writes occurred or database corruption suspected:**
  1. Do **not** blindly run destructive `downgrade`.
  2. Provision a clean recovery database instance and restore the pre-migration encrypted backup using Runbook 05 (`pg_restore` verified snapshot).
  3. Replay WAL/PITR up to the last known-good transaction timestamp prior to deployment.
  4. Repoint `DATABASE_URL` via KMS/deployment config and restart workers.

## 3. Post-Rollback Verification
- Re-verify `alembic current`, HTTP 200 on `/health/ready`, and zero 5xx spikes in structured logs.
