# MediNexus AI — Database Backup, Verification & Disaster Recovery Guide

## 1. Overview & Strict Safety Rules

This procedure defines the database backup and isolated restore verification standard for MediNexus AI.

### Mandatory Rules
1. **Never perform destructive commands against the active database**:
   - `DROP DATABASE`
   - `DROP TABLE`
   - `TRUNCATE`
   - `DELETE FROM` without review
2. **Never restore a backup over an active database**:
   - Backup testing must strictly occur in an isolated temporary database or temporary container target.
3. **Zero credential / PII leakage**:
   - Never commit `.sql`, `.dump`, or `.env` files to Git.
   - Do not print passwords or patient records in logs.

---

## 2. Configuration & Detected Stack

- **Primary Database Engine**: PostgreSQL (`postgresql+asyncpg`)
- **Configured Database Name**: `medinexus`
- **Default Port**: `5432`
- **Container Service**: `backend/docker-compose.yml` (`db` service with `postgres:18-alpine`)
- **Alembic Base Revision**: `0001_initial_schema`

---

## 3. Execution Commands (PowerShell)

All commands should be executed from the project root (`medinexus-ai/medinexus-ai/`):

### A. Read-Only Database Inspection
Inspects target configuration, connection parameters, and driver without exposing secrets:
```powershell
.\database\backup_and_restore.ps1 -Action inspect
```

### B. Create Point-in-Time Backup (Native pg_dump)
Generates a timestamped custom archive (`.dump`) in `database/backups/`:
```powershell
.\database\backup_and_restore.ps1 -Action backup
```
*Direct Python alternative:*
```powershell
python database/backup_and_restore.py --action backup
```

### C. Verify Backup in Isolated Temporary Target
Executes a backup, restores it strictly into a dynamically named temporary database (`medinexus_verify_temp_<timestamp>`), verifies table integrity, and tears down only the temporary database:
```powershell
.\database\backup_and_restore.ps1 -Action verify
```
*Direct Python alternative:*
```powershell
python database/backup_and_restore.py --action verify
```

### D. Containerized Backup (Docker)
When running PostgreSQL inside Docker without local PostgreSQL CLI tools installed on the host:
```powershell
.\database\backup_and_restore.ps1 -Action docker
```
*Direct Docker CLI:*
```powershell
docker exec -t backend-db-1 pg_dump -U postgres -d medinexus > database/backups/medinexus_backup.sql
```

---

## 4. Disaster Recovery & Restoring from Backup

To restore from a verified backup into a target database (e.g. during planned maintenance or disaster recovery):

### Native PostgreSQL Restore:
```powershell
pg_restore -h localhost -p 5432 -U postgres -d medinexus -v database/backups/<backup_filename>.dump
```

### Docker Container Restore:
```powershell
docker exec -i backend-db-1 psql -U postgres -d medinexus < database/backups/<backup_filename>.sql
```

---

## 5. Failure Handling & Prerequisites

| Condition | Cause | Remediation |
| :--- | :--- | :--- |
| `Executable not found: pg_dump` | PostgreSQL client tools are not in Windows PATH | Use the Docker backup mode: `.\database\backup_and_restore.ps1 -Action docker` |
| `Connection refused on port 5432` | PostgreSQL is not started | Start the database container: `cd backend; docker compose up -d db` |
| `Access denied on command execution` | Windows restricted permissions | Run script within authorized administrative PowerShell session or verify user rights |
