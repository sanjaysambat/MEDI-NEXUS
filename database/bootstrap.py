#!/usr/bin/env python3
"""Standalone bootstrap script for the MediNexus database.

This script validates the configured database URL and creates the current
SQLAlchemy schema if the database is available. It defaults to SQLite for local
workflows when no PostgreSQL URL is configured so it can run in lightweight
environments.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.models import Base


def get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    return "sqlite+aiosqlite:///./medinexus_local.db"


async def main() -> int:
    database_url = get_database_url()
    engine = create_async_engine(database_url, pool_pre_ping=True)

    try:
        async with engine.begin() as connection:
            try:
                await connection.execute(text("SELECT 1"))
            except Exception:
                # SQLite supports SELECT 1, but a real Postgres server might still
                # be unreachable. The exception is surfaced to the user below.
                raise

        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        print(f"Database ok: {database_url}")
        print("Schema ready for MediNexus models.")
        return 0
    except Exception as exc:  # pragma: no cover - CLI bootstrap message
        print(f"Database connection failed: {exc}")
        print("Set DATABASE_URL to a valid PostgreSQL connection string, for example:")
        print("postgresql+asyncpg://postgres:postgres@localhost:5432/medinexus")
        return 1
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
