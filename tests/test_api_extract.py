"""Integration tests for the Extraction API endpoints."""

from datetime import datetime
from unittest.mock import MagicMock, AsyncMock, patch
from fastapi.testclient import TestClient

from src.main import app
from src.models.database import get_db_session

client = TestClient(app)


def override_get_db(mock_session):
    async def _get_db_override():
        yield mock_session
    app.dependency_overrides[get_db_session] = _get_db_override


def test_trigger_extraction_document_not_found():
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None))
    )
    override_get_db(mock_session)

    response = client.post("/api/v1/extract/nonexistent-doc-id")
    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert "Document not found" in response.json()["detail"]


def test_trigger_extraction_wrong_status():
    """Documents not yet parsed cannot be extracted."""
    mock_doc = MagicMock()
    mock_doc.id = "abc-123"
    mock_doc.status = "uploaded"   # Not parsed yet

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=mock_doc))
    )
    override_get_db(mock_session)

    response = client.post("/api/v1/extract/abc-123")
    app.dependency_overrides.clear()

    assert response.status_code == 400
    assert "parsed" in response.json()["detail"].lower()


def test_trigger_extraction_success():
    """Parsed documents should accept extraction trigger."""
    mock_doc = MagicMock()
    mock_doc.id = "abc-123"
    mock_doc.status = "parsed"

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=mock_doc))
    )
    mock_session.commit = AsyncMock()
    override_get_db(mock_session)

    with patch("fastapi.BackgroundTasks.add_task"):
        response = client.post("/api/v1/extract/abc-123")
    app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "extracting"
    assert data["document_id"] == "abc-123"


def test_get_extraction_results_not_found():
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None))
    )
    override_get_db(mock_session)

    response = client.get("/api/v1/extract/nonexistent-doc-id/results")
    app.dependency_overrides.clear()

    assert response.status_code == 404


def test_get_extraction_results_success():
    """Should return normalized extraction result with correct fields."""
    mock_extraction = MagicMock()
    mock_extraction.id = "00000000-0000-0000-0000-000000000001"
    mock_extraction.document_id = "00000000-0000-0000-0000-000000000002"
    mock_extraction.model_version = "groq/llama-3.3-70b-versatile"
    mock_extraction.fields = {"vendor": "Acme Corp", "total": 100.0}
    mock_extraction.overall_confidence = 0.9
    mock_extraction.validation_passed = True
    mock_extraction.validation_errors = []
    mock_extraction.inference_time_ms = 1200
    mock_extraction.tokens_used = 0
    mock_extraction.cost_usd = 0.0
    mock_extraction.status = "auto_approved"
    mock_extraction.created_at = datetime(2024, 1, 15, 12, 0, 0)

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=mock_extraction))
    )
    override_get_db(mock_session)

    response = client.get("/api/v1/extract/doc-001/results")
    app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["model_version"] == "groq/llama-3.3-70b-versatile"
    assert data["overall_confidence"] == 0.9
    assert "vendor" in data["fields"]