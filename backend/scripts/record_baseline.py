import asyncio
import os
import sys
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:sanju%402005@127.0.0.1:5432/medinexus")

async def record_baseline():
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as conn:
        res = await conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"))
        tables = [row[0] for row in res.fetchall()]
        print(f"Total tables found: {len(tables)}")
        
        counts = {}
        for tbl in tables:
            r = await conn.execute(text(f'SELECT count(*) FROM "{tbl}"'))
            count = r.scalar()
            counts[tbl] = count
            if count > 0:
                print(f"  {tbl}: {count}")
                
    await engine.dispose()
    return counts

if __name__ == "__main__":
    asyncio.run(record_baseline())
