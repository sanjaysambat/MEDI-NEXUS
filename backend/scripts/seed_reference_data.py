import argparse
import asyncio
import json
import logging
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import SessionLocal
from app.seeds.seed_engine import ReferenceSeedEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("seed_runner")

async def main():
    parser = argparse.ArgumentParser(description="MediNexus Reference Data Ingestion & Seeding Engine")
    parser.add_argument("--dry-run", action="store_true", help="Simulate seeding without committing database changes")
    parser.add_argument("--rollback", type=str, help="Roll back records created under specific batch_id UUID")
    args = parser.parse_args()

    async with SessionLocal() as session:
        if args.rollback:
            try:
                batch_uuid = uuid.UUID(args.rollback)
            except ValueError:
                logger.error(f"Invalid UUID: {args.rollback}")
                sys.exit(1)
            logger.info(f"Initiating batch rollback for batch_id: {batch_uuid}")
            reverted = await ReferenceSeedEngine.rollback_batch(session, batch_uuid)
            logger.info(f"Rollback complete: {reverted} provenance links and associated entities purged.")
            return

        engine = ReferenceSeedEngine(session, dry_run=args.dry_run)
        stats = await engine.run_all()
        print("\n================ SEED EXECUTION SUMMARY ================")
        print(json.dumps(stats, indent=2))
        print("========================================================\n")

if __name__ == "__main__":
    asyncio.run(main())
