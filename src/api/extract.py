"""
FastAPI Routes for LLM Field Extraction.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from src.models.database import get_db_session, async_session_maker, Document, ExtractionSchema, Extraction
from src.models.schemas import DocumentStatus, ExtractionResult, ExtractionStatus, FieldExtraction

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/extract", tags=["extraction"])


async def _extract_background_task(doc_id: str) -> None:
    """Background task: load schema → extract → validate → persist."""
    from src.extraction.extractor import ExtractorEngine
    from src.extraction.validator import FieldValidator

    async with async_session_maker() as session:
        try:
            # Load document
            result = await session.execute(select(Document).where(Document.id == doc_id))
            doc = result.scalar_one_or_none()
            if not doc:
                return

            if not doc.raw_text:
                doc.status = DocumentStatus.FAILED.value
                doc.error_message = (
                    "Document has no extractable text. "
                    "Only text-based PDFs, DOCX, TXT, and MD files are supported."
                )
                await session.commit()
                return

            # User must have selected a document type at upload
            if not doc.document_type:
                doc.status = DocumentStatus.FAILED.value
                doc.error_message = "No document type selected. Please re-upload and select a type."
                await session.commit()
                return

            # Load schema
            schema_result = await session.execute(
                select(ExtractionSchema).where(
                    ExtractionSchema.document_type == doc.document_type
                )
            )
            schema = schema_result.scalar_one_or_none()
            if not schema:
                doc.status = DocumentStatus.FAILED.value
                doc.error_message = f"No schema found for document type: {doc.document_type}"
                await session.commit()
                return

            # Run extraction
            engine = ExtractorEngine()
            result_data = await engine.extract(doc.raw_text, schema)

            # Run validation
            validation_passed, validation_errors = FieldValidator.validate(
                result_data["fields"], schema
            )

            # Determine review status
            confidence = result_data["overall_confidence"]
            if validation_passed and confidence >= 0.7:
                ext_status = ExtractionStatus.AUTO_APPROVED.value
            else:
                ext_status = ExtractionStatus.NEEDS_REVIEW.value

            # Persist extraction
            extraction = Extraction(
                document_id=doc.id,
                model_version=result_data["model_version"],
                fields=result_data["fields"],
                overall_confidence=confidence,
                validation_passed=validation_passed,
                validation_errors=validation_errors,
                inference_time_ms=result_data["processing_time_ms"],
                cost_usd=result_data["cost_usd"],
                tokens_used=result_data["tokens_used"],
                status=ext_status,
            )
            session.add(extraction)

            doc.status = DocumentStatus.EXTRACTED.value
            doc.processing_time_ms = result_data["processing_time_ms"]
            await session.commit()

        except Exception as e:
            logger.error(f"Extraction task failed for document {doc_id}: {e}", exc_info=True)
            # Use a FRESH session — the main session may be in a rolled-back/bad state
            # after the exception (e.g. a failed commit leaves the transaction invalidated).
            # If we reuse the same session, the status update also fails silently and the
            # document stays stuck at "extracting" forever, causing a frontend poll timeout.
            try:
                async with async_session_maker() as err_session:
                    err_result = await err_session.execute(select(Document).where(Document.id == doc_id))
                    doc = err_result.scalar_one_or_none()
                    if doc:
                        doc.status = DocumentStatus.FAILED.value
                        doc.error_message = str(e)[:500]
                        await err_session.commit()
            except Exception as inner_e:
                logger.error(f"Failed to mark document {doc_id} as failed: {inner_e}")


@router.post(
    "/{document_id}",
    summary="Trigger LLM extraction for a parsed document",
)
async def trigger_extraction(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db_session),
):
    """
    Kick off the LLM extraction pipeline for a document that has finished parsing.
    Returns immediately; poll `GET /api/v1/extract/{document_id}/results` for results.
    """
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if doc.status not in ("parsed", "extracted", "needs_review"):
        raise HTTPException(
            status_code=400,
            detail=f"Document must be in 'parsed' state to extract. Current status: {doc.status}",
        )

    doc.status = DocumentStatus.EXTRACTING.value
    await db.commit()

    from src.worker import enqueue_task
    await enqueue_task(
        "extract_document", _extract_background_task, background_tasks,
        document_id,
    )

    return {"document_id": document_id, "status": "extracting", "message": "Extraction started"}


@router.get(
    "/{document_id}/results",
    response_model=ExtractionResult,
    summary="Get extraction results for a document",
)
async def get_extraction_results(
    document_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """Retrieve the latest extraction result for a document."""
    result = await db.execute(
        select(Extraction)
        .where(Extraction.document_id == document_id)
        .order_by(Extraction.created_at.desc())
        .limit(1)
    )
    extraction = result.scalar_one_or_none()

    if not extraction:
        raise HTTPException(
            status_code=404,
            detail="No extraction found. The document may still be processing or has not been extracted yet.",
        )

    # Normalize fields to FieldExtraction schema (handle flat dict from LLM)
    overall_conf = extraction.overall_confidence or 0.0
    normalized_fields: dict[str, FieldExtraction] = {}
    raw_fields = extraction.fields or {}
    for key, val in raw_fields.items():
        if isinstance(val, dict) and "value" in val:
            raw_val = val["value"]
            has_value = raw_val is not None and str(raw_val).strip() not in ("", "null", "None", "N/A")
            normalized_fields[key] = FieldExtraction(
                value=raw_val,
                confidence=val.get("confidence", overall_conf if has_value else 0.0),
            )
        else:
            has_value = val is not None and str(val).strip() not in ("", "null", "None", "N/A")
            normalized_fields[key] = FieldExtraction(
                value=val,
                confidence=overall_conf if has_value else 0.0,
            )

    try:
        ext_status = ExtractionStatus(extraction.status)
    except ValueError:
        ext_status = ExtractionStatus.NEEDS_REVIEW

    return ExtractionResult(
        id=extraction.id,
        document_id=extraction.document_id,
        model_version=extraction.model_version,
        fields=normalized_fields,
        overall_confidence=extraction.overall_confidence,
        validation_passed=extraction.validation_passed,
        validation_errors=extraction.validation_errors or [],
        tokens_used=extraction.tokens_used,
        inference_time_ms=extraction.inference_time_ms,
        cost_usd=extraction.cost_usd,
        status=ext_status,
        created_at=extraction.created_at,
    )