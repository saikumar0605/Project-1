"""Integration tests for the Documents API endpoints."""

import uuid
from datetime import datetime, timezone

from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient

from src.main import app
from src.models.database import get_db_session

client = TestClient(app)


def override_get_db(mock_session):
    async def _get_db_override():
        yield mock_session
    app.dependency_overrides[get_db_session] = _get_db_override


def _health_mock():
    """Patch the LLM router for health check tests.

    get_model_router is a local import inside health_check(), so patch it
    at the source module — not src.main.
    """
    mock_router = MagicMock()
    mock_router.health_check = AsyncMock(return_value={
        "backend": "groq",
        "model": "llama-3.3-70b-versatile",
        "healthy": True,
    })
    return patch("src.serving.model_router.get_model_router", return_value=mock_router)


def test_health_check():
    with _health_mock():
        response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"
    assert data["llm_backend"] == "groq"
    assert data["llm_model"] == "llama-3.3-70b-versatile"
    assert data["llm_healthy"] is True


def test_upload_invalid_file_type():
    """Unsupported file types should be rejected with 400."""
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("test.exe", b"some content", "application/octet-stream")},
    )
    assert response.status_code == 400
    assert "Unsupported format" in response.json()["detail"]


def test_upload_file_too_large():
    """Files over 10 MB should be rejected with 413."""
    big_content = b"0" * (11 * 1024 * 1024)

    mock_schema = MagicMock()
    mock_schema.document_type = "invoice"

    mock_session = AsyncMock()
    # First execute = schema lookup (return mock schema), rest = don't care
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=mock_schema))
    )
    override_get_db(mock_session)

    # Mock aiofiles.open so no actual file is written to disk during the test
    mock_aio = MagicMock()
    mock_aio_file = AsyncMock()
    mock_aio_file.write = AsyncMock()
    mock_aio.__aenter__ = AsyncMock(return_value=mock_aio_file)
    mock_aio.__aexit__ = AsyncMock(return_value=False)

    with patch("aiofiles.open", return_value=mock_aio), \
         patch("fastapi.BackgroundTasks.add_task"):
        response = client.post(
            "/api/v1/documents/upload",
            files={"file": ("large.pdf", big_content, "application/pdf")},
            data={"schema_id": "test-schema-id"},
        )
    app.dependency_overrides.clear()

    assert response.status_code == 413
    assert "10 MB" in response.json()["detail"]


def test_get_document_not_found():
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None))
    )
    override_get_db(mock_session)

    response = client.get("/api/v1/documents/nonexistent-id-12345")
    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_delete_document_not_found():
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None))
    )
    override_get_db(mock_session)

    response = client.delete("/api/v1/documents/nonexistent-id-12345")
    app.dependency_overrides.clear()

    assert response.status_code == 404


# ── Deduplication tests ─────────────────────────────────────────────────────


def _make_mock_aiofiles():
    """Create a mock for aiofiles.open context manager."""
    mock_aio = MagicMock()
    mock_aio_file = AsyncMock()
    mock_aio_file.write = AsyncMock()
    mock_aio.__aenter__ = AsyncMock(return_value=mock_aio_file)
    mock_aio.__aexit__ = AsyncMock(return_value=False)
    return mock_aio


def test_duplicate_upload_returns_existing_document():
    """Uploading a file with the same hash should return the existing document."""
    content = b"duplicate invoice content"

    # Existing document record (the "original" upload)
    doc_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    existing_doc = MagicMock()
    existing_doc.id = doc_id
    existing_doc.filename = "original.pdf"
    existing_doc.original_filename = "original.pdf"
    existing_doc.file_type = "pdf"
    existing_doc.file_size_bytes = len(content)
    existing_doc.file_hash = "abc123"
    existing_doc.page_count = 1
    existing_doc.document_type = "invoice"
    existing_doc.classification_confidence = None
    existing_doc.status = "parsed"
    existing_doc.processing_time_ms = 100
    existing_doc.error_message = None
    existing_doc.created_at = now
    existing_doc.updated_at = now

    mock_schema = MagicMock()
    mock_schema.document_type = "invoice"

    mock_session = AsyncMock()
    # First execute: schema lookup → found
    # Second execute: hash dedup check → found existing doc
    call_count = 0
    def side_effect_execute(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        result = MagicMock()
        if call_count == 1:
            result.scalar_one_or_none = MagicMock(return_value=mock_schema)
        else:
            result.scalar_one_or_none = MagicMock(return_value=existing_doc)
        return result

    mock_session.execute = AsyncMock(side_effect=side_effect_execute)
    override_get_db(mock_session)

    with patch("aiofiles.open", return_value=_make_mock_aiofiles()), \
         patch("src.api.documents.Path.unlink"):
        response = client.post(
            "/api/v1/documents/upload",
            files={"file": ("copy.pdf", content, "application/pdf")},
            data={"schema_id": "test-schema-id"},
        )
    app.dependency_overrides.clear()

    assert response.status_code == 202
    data = response.json()
    # Should return the EXISTING document, not create a new one
    assert data["id"] == doc_id
    assert data["original_filename"] == "original.pdf"
    # session.add should NOT have been called (no new document created)
    mock_session.add.assert_not_called()


def test_unique_upload_creates_new_document():
    """Uploading a file with a new hash should create a new document."""
    content = b"unique invoice content"

    mock_schema = MagicMock()
    mock_schema.document_type = "invoice"

    now = datetime.now(timezone.utc)
    mock_session = MagicMock()

    # First execute: schema lookup → found
    # Second execute: hash dedup check → no match
    call_count = 0
    def side_effect_execute(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        result = MagicMock()
        if call_count == 1:
            result.scalar_one_or_none = MagicMock(return_value=mock_schema)
        else:
            result.scalar_one_or_none = MagicMock(return_value=None)
        return result

    mock_session.execute = AsyncMock(side_effect=side_effect_execute)
    mock_session.commit = AsyncMock()

    # After commit + refresh, the doc object needs created_at/updated_at
    async def fake_refresh(doc):
        doc.created_at = now
        doc.updated_at = now
    mock_session.refresh = AsyncMock(side_effect=fake_refresh)

    override_get_db(mock_session)

    with patch("aiofiles.open", return_value=_make_mock_aiofiles()), \
         patch("src.worker.enqueue_task", new_callable=AsyncMock):
        response = client.post(
            "/api/v1/documents/upload",
            files={"file": ("new_invoice.pdf", content, "application/pdf")},
            data={"schema_id": "test-schema-id"},
        )
    app.dependency_overrides.clear()

    assert response.status_code == 202
    data = response.json()
    assert data["original_filename"] == "new_invoice.pdf"
    assert data["file_type"] == "pdf"
    assert data["status"] == "uploaded"
    # session.add SHOULD have been called (new document created)
    mock_session.add.assert_called_once()