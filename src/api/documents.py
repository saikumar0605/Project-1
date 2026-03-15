"""
FastAPI Routes for Document Upload and Management.
"""

import hashlib
import uuid
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Form, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func

from src.models.database import get_db_session, async_session_maker, Document, ExtractionSchema
from src.models.schemas import DocumentDetail, DocumentListResponse, DocumentStatus
from src.config import get_settings

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])
settings = get_settings()

_ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
_MAX_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

# Singleton parser — instantiated once, reused for every upload.
_parser = None


def _get_parser():
    global _parser
    if _parser is None:
        from src.parsing.simple_parser import SimpleParser
        _parser = SimpleParser()
    return _parser


async def _parse_document_background(file_path: str, doc_id: str) -> None:
    """Background task: parse document and update DB record."""
    async with async_session_maker() as session:
        try:
            result = await session.execute(select(Document).where(Document.id == doc_id))
            doc = result.scalar_one_or_none()
            if not doc:
                return

            parser = _get_parser()
            parsed = await parser.aparse(file_path)

            doc.raw_text = parsed.full_text
            doc.page_count = parsed.pages
            doc.processing_time_ms = parsed.processing_time_ms
            doc.status = DocumentStatus.PARSED.value
            await session.commit()

        except Exception as e:
            result = await session.execute(select(Document).where(Document.id == doc_id))
            doc = result.scalar_one_or_none()
            if doc:
                doc.status = DocumentStatus.FAILED.value
                doc.error_message = str(e)[:500]
                await session.commit()


@router.post(
    "/upload",
    response_model=DocumentDetail,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a document for processing",
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    schema_id: str | None = Form(None),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Upload a document (PDF, DOCX, TXT, MD).
    A document type (schema) must be selected.
    The document is saved and parsed asynchronously in the background.
    Poll `GET /api/v1/documents/{id}` to check when status is `parsed`.
    """
    ext = Path(file.filename).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported format '{ext}'. Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}",
        )

    if schema_id:
        result = await db.execute(
            select(ExtractionSchema).where(ExtractionSchema.id == schema_id)
        )
        schema = result.scalar_one_or_none()
        if not schema:
            raise HTTPException(status_code=404, detail="Schema not found")
        doc_type = schema.document_type
    else:
        # Default to auto_extract — LLM detects type and extracts all fields
        result = await db.execute(
            select(ExtractionSchema).where(
                ExtractionSchema.document_type == "auto_extract"
            )
        )
        schema = result.scalar_one_or_none()
        if not schema:
            raise HTTPException(
                status_code=500,
                detail="Auto-extract schema not found. Restart the server to seed defaults.",
            )
        doc_type = "auto_extract"

    # Save file with UUID prefix to avoid name collisions
    file_id = str(uuid.uuid4())
    stored_filename = f"{file_id}{ext}"
    upload_path = settings.upload_path / stored_filename

    import aiofiles

    file_size = 0
    sha256 = hashlib.sha256()
    try:
        async with aiofiles.open(upload_path, "wb") as buf:
            while chunk := file.file.read(1024 * 1024):
                file_size += len(chunk)
                if file_size > _MAX_SIZE_BYTES:
                    upload_path.unlink(missing_ok=True)
                    raise HTTPException(
                        status_code=413,
                        detail="File too large. Maximum size is 10 MB.",
                    )
                sha256.update(chunk)
                await buf.write(chunk)
    finally:
        await file.close()

    file_hash = sha256.hexdigest()

    # Check for duplicate (same content already uploaded)
    existing_result = await db.execute(
        select(Document).where(Document.file_hash == file_hash)
    )
    existing_doc = existing_result.scalar_one_or_none()
    if existing_doc:
        # If the duplicate is stuck or failed, re-trigger parsing
        if existing_doc.status in ("uploaded", "failed"):
            existing_doc.status = DocumentStatus.UPLOADED.value
            existing_doc.error_message = None
            existing_doc.document_type = doc_type
            await db.commit()
            await db.refresh(existing_doc)
            # Keep the original file, discard the new copy
            upload_path.unlink(missing_ok=True)
            original_path = settings.upload_path / existing_doc.filename
            from src.worker import enqueue_task
            await enqueue_task(
                "parse_document", _parse_document_background, background_tasks,
                str(original_path), existing_doc.id,
            )
            return DocumentDetail.model_validate(existing_doc)

        # Already processed — return cached result
        upload_path.unlink(missing_ok=True)
        return DocumentDetail.model_validate(existing_doc)

    # Create DB record
    doc = Document(
        id=file_id,
        filename=stored_filename,
        original_filename=file.filename,
        file_type=ext.lstrip("."),
        file_size_bytes=file_size,
        file_hash=file_hash,
        document_type=doc_type,
        status=DocumentStatus.UPLOADED.value,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    # Kick off background parse (Redis worker if available, else in-process)
    from src.worker import enqueue_task
    await enqueue_task(
        "parse_document", _parse_document_background, background_tasks,
        str(upload_path), file_id,
    )

    return DocumentDetail.model_validate(doc)


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List all uploaded documents",
)
async def list_documents(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db_session),
):
    """List documents with optional status filter and pagination."""
    query = select(Document).order_by(Document.created_at.desc())

    if status_filter:
        query = query.where(Document.status == status_filter)

    count_result = await db.execute(select(func.count()).select_from(query.subquery()))
    total = count_result.scalar_one()

    offset = (page - 1) * per_page
    result = await db.execute(query.offset(offset).limit(per_page))
    docs = result.scalars().all()

    return DocumentListResponse(
        documents=[DocumentDetail.model_validate(d) for d in docs],
        total=total,
        page=page,
        per_page=per_page,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentDetail,
    summary="Get document details by ID",
)
async def get_document(document_id: str, db: AsyncSession = Depends(get_db_session)):
    """Retrieve document status, metadata, and parsed text."""
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return DocumentDetail.model_validate(doc)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document and its file",
)
async def delete_document(document_id: str, db: AsyncSession = Depends(get_db_session)):
    """Delete a document record and remove the uploaded file."""
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Remove stored file
    file_path = settings.upload_path / doc.filename
    file_path.unlink(missing_ok=True)

    await db.delete(doc)
    await db.commit()