"""
Seed script: inserts default extraction schemas for common document types.
Run once after first startup:
    python scripts/seed_schemas.py
"""

import asyncio
import uuid
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.future import select

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import get_settings
from src.models.database import Base, ExtractionSchema
from src.schemas_registry import DEFAULT_SCHEMAS

settings = get_settings()


async def seed():
    settings.data_path  # ensure data dir exists

    engine = create_async_engine(settings.database_url, echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as session:
        inserted = 0
        skipped = 0

        for s in DEFAULT_SCHEMAS:
            existing = await session.execute(
                select(ExtractionSchema).where(
                    ExtractionSchema.document_type == s["document_type"]
                )
            )
            if existing.scalar_one_or_none():
                print(f"  [skip]   {s['document_type']} (already exists)")
                skipped += 1
                continue

            schema = ExtractionSchema(
                id=str(uuid.uuid4()),
                document_type=s["document_type"],
                display_name=s["display_name"],
                schema_definition=s["schema_definition"],
                extraction_prompt=s["extraction_prompt"],
                validation_rules=s["validation_rules"],
            )
            session.add(schema)
            print(f"  [insert] {s['document_type']} — {s['display_name']}")
            inserted += 1

        await session.commit()
        print(f"\nDone. Inserted: {inserted}, Skipped: {skipped}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
