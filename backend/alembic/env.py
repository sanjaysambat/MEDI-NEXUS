import asyncio
import os
from pathlib import Path
import sys

from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_API_V2_DIR = _BACKEND_DIR / "api_v2"
if str(_API_V2_DIR) not in sys.path:
    sys.path.insert(0, str(_API_V2_DIR))

from app.core.config import get_settings
from app.db.base import Base
import app.models  # noqa: F401 - register all SQLAlchemy models on Base.metadata

target_metadata = Base.metadata
url = os.environ.get("ALEMBIC_DATABASE_URL") or get_settings().async_database_url


def _run(conn):
    context.configure(connection=conn, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def _online():
    engine = create_async_engine(url)
    async with engine.connect() as c:
        await c.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(_online())
