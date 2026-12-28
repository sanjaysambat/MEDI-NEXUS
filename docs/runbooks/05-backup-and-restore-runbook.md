# Runbook 05 – Encrypted Backup & Isolated Restore Verification

**Scope:** Creating AES-256-GCM encrypted PostgreSQL backups, preserving document vault integrity, and proving RTO/RPO via isolated restore drills.

## 1. Recovery Objectives (Staging Baseline)
- **Measured Staging Dump Time (`0017` schema, 84 tables):** ~`0.4s`
- **Measured Staging Isolated Restore Time (RTO):** ~`1.96s`
- **Target Production Policy:** Automated daily full encrypted `pg_dump` + continuous WAL/PITR (RPO <= 15 minutes with managed PITR; RPO <= 24h on snapshot tier), retained 30 days minimum in immutable offsite storage.

## 2. Executing Encrypted Backup & Automated Verify Drill
1. Export `BACKUP_ENCRYPTION_KEY_HEX` securely from KMS (64 hex chars = 32 bytes; never print or save into repo).
2. Run:
   ```bash
   python backend/api_v2/scripts/encrypted_backup_verify.py --verify-isolated --retention-days 30
   ```
3. Confirm generated `.manifest.json` reports:
   - `"cipher": "AES-256-GCM"`
   - `"isolated_restore_verified": true`
   - Expected `"restored_table_count"` and `"restored_alembic_revision"`
   - Valid `"plaintext_sha256"` matching decrypted verification check.

## 3. Encrypted Medical Document Vault Backup
- Back up `MEDICAL_DOCUMENT_STORAGE_PATH` binaries (contains `MNX1` AES-256-GCM + legacy Fernet ciphertext files) alongside PostgreSQL `medical_documents` metadata rows.
- Never rotate `MEDICAL_DOCUMENT_ENCRYPTION_KEY` without running a verified decrypt/re-encrypt migration over all stored ciphertext blobs.

## 4. Disaster Restore Into Clean Database
1. Decrypt `.dump.enc` using `decrypt_file_aes256_gcm` into a secured temporary volume (`chmod 600`) and verify `sha256` against `.manifest.json`.
2. Restore into a **brand-new** target database (`pg_restore --no-owner --no-privileges --dbname <target_db> <dump>`). Never overwrite a live DB in place.
3. Run `alembic current`, table count checks, and vault decryption test with a synthetic record before routing traffic.
