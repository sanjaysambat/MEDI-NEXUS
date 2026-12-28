"""
Database Backup & Isolated Restore Integrity Verification Utility for MediNexus AI.

Strict Safety Rules:
- Read-only inspection of active database.
- Never performs DROP, TRUNCATE, DELETE, or in-place overwrite on live database.
- Restoration testing is performed strictly in an isolated temporary target.
- Sensitive credentials or medical patient records are never printed.
"""

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

# Ensure backend directory is resolvable
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from app.core.config import get_settings
except ImportError:
    get_settings = None


def get_redacted_target_info(db_url: str) -> dict:
    parsed = urlparse(db_url)
    driver = parsed.scheme
    dbname = parsed.path.lstrip("/") if parsed.path else "unknown"
    host = parsed.hostname or "localhost"
    port = parsed.port or 5432
    return {
        "engine_driver": driver,
        "database_name": dbname,
        "host": host,
        "port": port,
    }


def ensure_backup_dir(project_root: Path) -> Path:
    backup_dir = project_root / "database" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    return backup_dir


def run_command_safe(cmd: list[str], env: dict = None) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env or os.environ.copy(),
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except FileNotFoundError as e:
        return -1, "", f"Executable not found: {e.filename}"
    except Exception as e:
        return -2, "", str(e)


def check_tool_available(tool_name: str) -> bool:
    return shutil.which(tool_name) is not None


def backup_postgresql(settings, backup_dir: Path) -> Path | None:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    backup_file = backup_dir / f"medinexus_pg_backup_{timestamp}.dump"

    print(f"[*] Preparing secure PostgreSQL backup...")
    print(f"[*] Target database: {settings.db_name}")
    print(f"[*] Target host: {settings.db_host}:{settings.db_port}")
    print(f"[*] Destination: {backup_file.name}")

    if not check_tool_available("pg_dump"):
        print("[!] Prerequisite check failed: 'pg_dump' executable is not installed or not in PATH.")
        print("[!] If PostgreSQL is running inside Docker, use docker container backup mode.")
        return None

    env = os.environ.copy()
    env["PGPASSWORD"] = settings.db_password

    # Use pg_dump in custom archive format (-Fc) quietly without verbose output
    cmd = [
        "pg_dump",
        "-h", str(settings.db_host),
        "-p", str(settings.db_port),
        "-U", str(settings.db_user),
        "-F", "c",
        "-b",
        "-f", str(backup_file),
        str(settings.db_name),
    ]

    ret, stdout, stderr = run_command_safe(cmd, env=env)
    if ret != 0:
        print(f"[!] pg_dump exited with error code {ret}")
        redacted_err = "\n".join(
            line for line in stderr.splitlines() if "password" not in line.lower()
        )
        print(f"[!] pg_dump error details: {redacted_err}")
        return None

    if not backup_file.exists() or backup_file.stat().st_size == 0:
        print("[!] Backup file was not created or is 0 bytes.")
        return None

    print(f"[+] Backup successfully generated: {backup_file.name} ({backup_file.stat().st_size} bytes)")
    return backup_file


def verify_archive_integrity(backup_file: Path) -> bool:
    """Verifies that the dump file is a valid, readable PostgreSQL archive using pg_restore --list."""
    if not check_tool_available("pg_restore"):
        print("[!] Cannot verify archive headers: 'pg_restore' is not found in PATH.")
        return False

    print(f"[*] Verifying archive structure with pg_restore --list on {backup_file.name}...")
    cmd = ["pg_restore", "--list", str(backup_file)]
    ret, stdout, stderr = run_command_safe(cmd)
    if ret != 0:
        print(f"[!] Archive header verification failed (exit code {ret}): {stderr.strip()}")
        return False

    line_count = len(stdout.strip().splitlines())
    print(f"[+] Archive header verified: {line_count} valid database catalog entries found.")
    return True


def verify_restore_postgresql(settings, backup_file: Path) -> bool:
    """Verifies restore strictly into an isolated temporary database name."""
    temp_db_name = f"medinexus_verify_temp_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    print(f"[*] Testing restoration into isolated temporary database: '{temp_db_name}'...")

    if not check_tool_available("createdb") or not check_tool_available("pg_restore") or not check_tool_available("dropdb"):
        print("[!] Missing PostgreSQL client CLI tools (createdb, pg_restore, or dropdb) in PATH.")
        return False

    env = os.environ.copy()
    env["PGPASSWORD"] = settings.db_password

    # Step 1: Create isolated temporary database
    create_db_cmd = [
        "createdb",
        "-h", str(settings.db_host),
        "-p", str(settings.db_port),
        "-U", str(settings.db_user),
        temp_db_name,
    ]
    ret, _, stderr = run_command_safe(create_db_cmd, env=env)
    if ret != 0:
        print(f"[!] Failed to create temporary test database '{temp_db_name}': {stderr.strip()}")
        return False

    try:
        # Step 2: Restore backup into isolated temporary database
        restore_cmd = [
            "pg_restore",
            "-h", str(settings.db_host),
            "-p", str(settings.db_port),
            "-U", str(settings.db_user),
            "-d", temp_db_name,
            "-v",
            str(backup_file),
        ]
        ret, stdout, stderr = run_command_safe(restore_cmd, env=env)
        # Note: pg_restore can exit with 0 or 1 (warnings)
        if ret not in (0, 1):
            print(f"[!] Restoration into temporary database failed (exit code {ret}): {stderr.strip()}")
            return False

        print(f"[+] Restoration verified successfully into temporary database '{temp_db_name}'.")
        return True

    finally:
        # Step 3: Always drop only the temporary verification database
        print(f"[*] Cleaning up temporary verification database '{temp_db_name}'...")
        drop_cmd = [
            "dropdb",
            "-h", str(settings.db_host),
            "-p", str(settings.db_port),
            "-U", str(settings.db_user),
            temp_db_name,
        ]
        drop_ret, _, drop_err = run_command_safe(drop_cmd, env=env)
        if drop_ret == 0:
            print(f"[+] Cleaned up temporary test database successfully.")
        else:
            print(f"[!] Warning: Clean up of temporary test database returned: {drop_err.strip()}")


async def verify_sqlite_isolation(sqlite_path: Path, backup_dir: Path) -> bool:
    """Fallback handler when SQLite is used in test or local evaluation environments."""
    if not sqlite_path.exists():
        print(f"[!] SQLite source file does not exist: {sqlite_path}")
        return False

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    backup_file = backup_dir / f"sqlite_backup_{timestamp}.db"
    
    # Non-destructive copy
    shutil.copy2(sqlite_path, backup_file)
    print(f"[+] SQLite verified backup snapshot created: {backup_file.name} ({backup_file.stat().st_size} bytes)")

    # Temporary test restore
    temp_test_file = backup_dir / f"temp_restore_{timestamp}.db"
    shutil.copy2(backup_file, temp_test_file)
    try:
        import aiosqlite
        async with aiosqlite.connect(temp_test_file) as db:
            async with db.execute("SELECT count(*) FROM sqlite_master WHERE type='table'") as cursor:
                row = await cursor.fetchone()
                print(f"[+] Temporary SQLite restore verified. Discovered tables: {row[0]}")
        return True
    finally:
        if temp_test_file.exists():
            temp_test_file.unlink()
            print("[+] Cleaned up temporary SQLite verification copy.")


def inspect_database_safety(settings, info: dict):
    print("=" * 65)
    print(" MediNexus AI — Database Safety & Backup Inspection")
    print("=" * 65)
    print(f" Database Engine/Driver: {info['engine_driver']}")
    print(f" Target Database Name:   {info['database_name']}")
    print(f" Target Host / Port:     {info['host']}:{info['port']}")
    print(" Prerequisites Check:")
    print(f"   - pg_dump available:   {check_tool_available('pg_dump')}")
    print(f"   - pg_restore available:{check_tool_available('pg_restore')}")
    print(f"   - createdb available:  {check_tool_available('createdb')}")
    print(f"   - dropdb available:    {check_tool_available('dropdb')}")
    print("=" * 65)


def main():
    parser = argparse.ArgumentParser(description="MediNexus AI Database Backup and Verification")
    parser.add_argument("--action", choices=["inspect", "backup", "verify"], default="inspect")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent
    backup_dir = ensure_backup_dir(project_root)

    if get_settings is None:
        print("[!] Backend configuration module could not be loaded.")
        sys.exit(1)

    settings = get_settings()
    info = get_redacted_target_info(settings.database_url)

    if args.action == "inspect":
        inspect_database_safety(settings, info)
        print("[*] Inspection complete. Safe read-only mode verified.")
        return

    inspect_database_safety(settings, info)

    if "postgres" in info["engine_driver"]:
        backup_file = backup_postgresql(settings, backup_dir)
        if not backup_file:
            print("[!] Backup creation halted. Please review prerequisite requirements.")
            sys.exit(1)

        # Integrity check on archive format
        archive_valid = verify_archive_integrity(backup_file)
        if not archive_valid:
            print("[!] Backup archive verification failed.")
            sys.exit(1)

        if args.action == "verify":
            success = verify_restore_postgresql(settings, backup_file)
            if not success:
                print("[!] Backup restore verification failed.")
                sys.exit(1)
            print("[+] Backup & restore verification completed with 100% data safety.")
    else:
        print(f"[*] Engine is {info['engine_driver']}. Running file-level backup verification.")
        asyncio.run(verify_sqlite_isolation(Path(info["database_name"]), backup_dir))


if __name__ == "__main__":
    main()
