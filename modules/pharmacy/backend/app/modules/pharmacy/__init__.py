"""Step 10 — Pharmacy + Medication Management.

Mount in your existing FastAPI app:
    from app.modules.pharmacy import router as pharmacy_router
    app.include_router(pharmacy_router, prefix="/api")
"""
from .router import router  # noqa: F401
