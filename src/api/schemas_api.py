"""
FastAPI Routes for managing Extraction Schemas.
Schemas define which fields to extract from each document type.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from src.models.database import get_db_session, ExtractionSchema

router = APIRouter(prefix="/api/v1/schemas", tags=["schemas"])


class SchemaCreate(BaseModel):
    document_type: str
    display_name: str
    schema_definition: dict[str, Any]
    extraction_prompt: str = ""
    validation_rules: list[dict] = []


class SchemaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    document_type: str
    display_name: str
    schema_definition: dict[str, Any]
    validation_rules: list[dict]
    sample_count: int = 0

    @field_validator("sample_count", mode="before")
    @classmethod
    def coerce_none_to_zero(cls, v: object) -> int:
        return 0 if v is None else v


@router.get("", response_model=list[SchemaResponse], summary="List all extraction schemas")
async def list_schemas(db: AsyncSession = Depends(get_db_session)):
    """Return all registered extraction schemas."""
    result = await db.execute(select(ExtractionSchema).order_by(ExtractionSchema.display_name))
    schemas = result.scalars().all()
    return [SchemaResponse.model_validate(s) for s in schemas]


@router.get("/{schema_id}", response_model=SchemaResponse, summary="Get schema by ID or document_type")
async def get_schema(schema_id: str, db: AsyncSession = Depends(get_db_session)):
    """Get a single schema by its ID or document_type slug."""
    result = await db.execute(
        select(ExtractionSchema).where(
            (ExtractionSchema.id == schema_id)
            | (ExtractionSchema.document_type == schema_id)
        )
    )
    schema = result.scalar_one_or_none()
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")
    return SchemaResponse.model_validate(schema)


@router.post(
    "",
    response_model=SchemaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new extraction schema",
)
async def create_schema(body: SchemaCreate, db: AsyncSession = Depends(get_db_session)):
    """Register a new document type and its extraction schema."""
    # Check for duplicate
    existing = await db.execute(
        select(ExtractionSchema).where(
            ExtractionSchema.document_type == body.document_type
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail=f"Schema for document_type '{body.document_type}' already exists",
        )

    schema = ExtractionSchema(
        id=str(uuid.uuid4()),
        document_type=body.document_type,
        display_name=body.display_name,
        schema_definition=body.schema_definition,
        extraction_prompt=body.extraction_prompt,
        validation_rules=body.validation_rules,
    )
    db.add(schema)
    await db.commit()
    await db.refresh(schema)
    return SchemaResponse.model_validate(schema)


@router.delete(
    "/{schema_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an extraction schema",
)
async def delete_schema(schema_id: str, db: AsyncSession = Depends(get_db_session)):
    """Delete a schema. Will fail if documents reference this schema type."""
    result = await db.execute(
        select(ExtractionSchema).where(ExtractionSchema.id == schema_id)
    )
    schema = result.scalar_one_or_none()
    if not schema:
        raise HTTPException(status_code=404, detail="Schema not found")

    await db.delete(schema)
    await db.commit()