"""
Safe, non-destructive PostgreSQL connection and target validation script.
Checks connection to PostgreSQL using settings from backend/.env.
Strict Safety:
- Never prints passwords, secrets, or full connection strings.
- Only reports sanitized driver, database name, host, and connection status.
"""

import asyncio
import os
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from app.core.config import get_settings


async def test_connection():
    # Ensure fresh settings read from disk
    get_settings.cache_clear()
    settings = get_settings()

    from app.core.config import ENV_PATH
    print("=" * 60)
    print(" MediNexus AI — Database Connection Verification")
    print("=" * 60)
    print(f" Config file:  {ENV_PATH} (Exists: {ENV_PATH.exists()})")
    print(f" Host:         {settings.db_host}:{settings.db_port}")
    print(f" Database:     {settings.db_name}")
    print(f" User:         {settings.db_user}")
    print(" Driver:       postgresql+asyncpg")
    # Check if OS-level environment variable overrides .env
    os_env_set = "DATABASE_URL" in os.environ
    print(f" OS Env Override (DATABASE_URL): {'YES' if os_env_set else 'NO (using .env)'}")
    print("=" * 60)

    engine = None
    try:
        engine = create_async_engine(settings.database_url)
        async with engine.connect() as conn:
            res = await conn.execute(text("SELECT current_database(), current_user, version()"))
            db, user, ver = res.fetchone()
            print(f"[+] CONNECTION SUCCESSFUL!")
            print(f"    Connected Database: {db}")
            print(f"    Connected User:     {user}")
            print(f"    PostgreSQL Version: {ver.split(',')[0]}")
            
            # Check existing tables safely
            tables_res = await conn.execute(
                text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
            )
            count = tables_res.scalar()
            print(f"    Public Tables Count: {count}")
            
            # Check alembic_version table
            alembic_res = await conn.execute(
                text("SELECT table_name FROM information_schema.tables WHERE table_name = 'alembic_version' AND table_schema = 'public'")
            )
            alembic_table = alembic_res.scalar()
            print(f"    Alembic Version Table: {'Found' if alembic_table else 'Not found (clean DB)'}")
            
        return True
    except Exception as e:
        err_msg = str(e)
        if "password" in err_msg.lower():
            print("[!] Connection Failed: Authentication error (invalid password or user).")
        else:
            print(f"[!] Connection Failed: {type(e).__name__}: {err_msg}")
        return False
    finally:
        if engine is not None:
            await engine.dispose()


if __name__ == "__main__":
    success = asyncio.run(test_connection())
    sys.exit(0 if success else 1)
