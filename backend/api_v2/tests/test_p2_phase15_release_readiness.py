"""P2 Phase 15 Release Engineering, Login UI A11y/Responsive & Gitignore Verification Tests."""

from pathlib import Path

API_V2_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = API_V2_DIR.parent
REPO_ROOT = BACKEND_DIR.parent
FRONTEND_DIR = REPO_ROOT / "frontend"


def test_phase15_gitignore_excludes_sensitive_and_runtime_artifacts():
    """Verify canonical root .gitignore excludes secrets, dumps, encrypted backups, keys, PHI storage, and build/venv dirs."""
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    required_patterns = (
        "**/.env",
        "**/.env.*",
        "!**/.env.production.example",
        ".venv312/",
        "**/node_modules/",
        "**/.next/",
        "*.pem",
        "*.key",
        "backend/storage/",
        "backups/",
        "*.dump",
        "*.dump.enc",
        "*.enc",
    )
    for pattern in required_patterns:
        assert pattern in gitignore, f"Missing sensitive exclusion in root .gitignore: {pattern}"


def test_phase15_login_responsive_and_accessibility_remediation():
    """Verify login scene avoids tablet clipping/mobile overflow and login inputs expose persistent accessible labels."""
    scene = (FRONTEND_DIR / "src" / "components" / "auth" / "HospitalLoginScene.tsx").read_text(encoding="utf-8")
    assert "overflow-x-clip" in scene
    assert "fixed inset-0 lg:hidden overflow-hidden" in scene
    assert "pt-12 sm:pt-0" in scene
    assert "px-3 py-1 text-[11px] sm:px-4 sm:py-1.5 sm:text-xs" in scene

    form = (FRONTEND_DIR / "src" / "components" / "auth" / "LoginForm.tsx").read_text(encoding="utf-8")
    assert 'aria-label="Email address"' in form
    assert 'aria-label="Password"' in form
    assert "sr-only" not in form
    assert "focus-visible:outline-2" in form
