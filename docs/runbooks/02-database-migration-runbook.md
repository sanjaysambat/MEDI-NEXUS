# Runbook 02 – Controlled PostgreSQL Migration Execution

**Scope:** Safely upgrading PostgreSQL schema via Alembic (`0017` -> `0018` -> `0019` and future additive migrations).

## 1. Safety Prerequisites
1. Never run migrations automatically from application container startup (`docker-entrypoint.sh` intentionally does not run Alembic).
2. Confirm maintenance window approval is active.
3. Execute a verified pre-migration encrypted backup first (see Runbook 05):
   ```bash
   python backend/api_v2/scripts/encrypted_backup_verify.py --verify-isolated
   ```
4. Check current revision and pending heads:
   ```bash
   cd backend
   alembic current
   alembic heads
   ```

## 2. Pre-Migration Data Guard Checks
For `0018_expand_users_role_check` & `0019_fk_indexes_and_pharmacy_nonneg_check`:
- Verify zero negative stock rows before `0019`:
  ```sql
  SELECT COUNT(*) FROM pharmacy_inventory WHERE stock_quantity < 0;
  ```
- Verify zero unexpected role values in `users` before `0018`.

## 3. Execution Steps
1. Scale down/drain write workers or enable maintenance banner if schema locks could delay active clinical writes.
2. Point `ALEMBIC_DATABASE_URL` to target PostgreSQL using least-privilege DDL maintenance credentials (never print credentials in shell history).
3. Run:
   ```bash
   alembic upgrade head
   ```
4. Confirm expected head (`alembic current`) and run `GET /health/ready` + representative read checks (`/api/v1/patients`, `/api/v1/pharmacy/inventory`, `/api/v1/metrics`).
