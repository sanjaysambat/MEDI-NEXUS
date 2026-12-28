"""P2 Phase 9 Security Tests - SEC-C7: Alembic Canonical Integration & 12-Role CHECK Constraint."""

from pathlib import Path
import importlib.util

from app.models.user import QA_UNIFIED_WORKSPACE_ROLES, Role

BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
ALEMBIC_DIR = BACKEND_ROOT / "alembic"


def test_sec_c7_alembic_env_resolves_canonical_api_v2_settings_and_metadata():
    """backend/alembic/env.py imports canonical api_v2 config.get_settings and models.Base."""
    env_text = (ALEMBIC_DIR / "env.py").read_text(encoding="utf-8")
    assert "api_v2" in env_text
    assert "async_database_url" in env_text
    assert "from app.db.base import Base" in env_text


def test_sec_c7_migration_0018_covers_all_12_canonical_roles():
    """0018_expand_users_role_check aligns SQL CHECK constraint with all 12 Role enum values."""
    mig_path = ALEMBIC_DIR / "versions" / "0018_expand_users_role_check.py"
    assert mig_path.exists()

    spec = importlib.util.spec_from_file_location("mig_0018", mig_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.revision == "0018_expand_users_role_check"
    assert mod.down_revision == "0017_enterprise_hr_employee_quality_crud"

    enum_values = {r.value for r in Role}
    assert set(mod.CANONICAL_12_ROLES) == enum_values
    assert set(QA_UNIFIED_WORKSPACE_ROLES) == enum_values
    for specialist in ("NURSE", "PARAMEDIC", "RADIOLOGIST", "HR_ADMIN", "QUALITY_ADMIN"):
        assert specialist in mod.CANONICAL_12_ROLES
