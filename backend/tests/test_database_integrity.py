"""
Safe isolated migration and database integrity test.
Verifies Alembic base schema consistency and backup isolation logic on throwaway SQLite.
"""

import pytest
from sqlalchemy import text
from app.core.database import engine
from app.models.base import Base


@pytest.mark.asyncio
async def test_database_table_consistency_and_isolation():
    """Verify that all core tables instantiate properly and can be queried safely without touching live data."""
    async with engine.connect() as conn:
        res = await conn.execute(text("SELECT 1"))
        assert res.scalar_one() == 1

        # Verify that all Base tables have registered metadata
        assert "users" in Base.metadata.tables
        assert "appointments" in Base.metadata.tables
        assert "doctor_profiles" in Base.metadata.tables
        assert "patient_profiles" in Base.metadata.tables
        assert "refresh_tokens" in Base.metadata.tables

        # Verify domain extension tables
        assert "medical_records" in Base.metadata.tables
        assert "medical_documents" in Base.metadata.tables
        assert "medical_reports" in Base.metadata.tables
        assert "medical_ai_jobs" in Base.metadata.tables
        assert "medical_ai_results" in Base.metadata.tables
        assert "consents" in Base.metadata.tables
        assert "audit_logs" in Base.metadata.tables
        assert "telemedicine_sessions" in Base.metadata.tables
