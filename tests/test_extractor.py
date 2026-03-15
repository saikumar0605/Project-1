"""Unit tests for the async ExtractorEngine (Groq backend)."""

import pytest
from unittest.mock import patch, AsyncMock, MagicMock

from src.extraction.extractor import ExtractorEngine
from src.models.database import ExtractionSchema
from src.serving.llm_response import LLMResponse


@pytest.fixture
def schema():
    return ExtractionSchema(
        document_type="invoice",
        display_name="Invoice",
        extraction_prompt="",
        schema_definition={
            "fields": [
                {"name": "vendor", "type": "string", "required": True},
                {"name": "total", "type": "number", "required": True},
                {"name": "date", "type": "date"},
            ]
        },
        validation_rules=[],
    )


@pytest.fixture
def engine():
    return ExtractorEngine()


def _mock_router(response_text: str, tokens_used: int = 100, cost_usd: float = 0.0):
    """Helper to create a mock ModelRouter returning an LLMResponse."""
    llm_resp = LLMResponse(text=response_text, tokens_used=tokens_used, cost_usd=cost_usd)
    mock = MagicMock()
    mock.complete = AsyncMock(return_value=llm_resp)
    mock.active_model = "llama-3.3-70b-versatile"
    mock.backend = "groq"
    return mock


@pytest.mark.asyncio
async def test_extraction_success(engine, schema):
    response = '{"vendor": "Acme Corp", "total": 100.0, "date": "2024-01-15"}'

    with patch("src.extraction.extractor.get_model_router", return_value=_mock_router(response)), \
         patch("src.extraction.extractor.settings") as mock_settings:
        mock_settings.groq_model = "llama-3.3-70b-versatile"

        result = await engine.extract("Invoice from Acme Corp. Total: $100.00", schema)

    assert result["status"] == "completed"
    # Fields are wrapped with per-field confidence
    assert result["fields"]["vendor"]["value"] == "Acme Corp"
    assert result["fields"]["vendor"]["confidence"] > 0.0
    assert result["fields"]["total"]["value"] == 100.0
    assert result["fields"]["date"]["value"] == "2024-01-15"
    assert result["overall_confidence"] > 0.0
    assert result["backend"] == "groq"
    assert result["tokens_used"] == 100


@pytest.mark.asyncio
async def test_extraction_empty_response_gives_failed(engine, schema):
    response = "{}"  # Empty but valid JSON — no fields extracted

    with patch("src.extraction.extractor.get_model_router", return_value=_mock_router(response)), \
         patch("src.extraction.extractor.settings") as mock_settings:
        mock_settings.groq_model = "llama-3.3-70b-versatile"

        result = await engine.extract("blank doc", schema)

    assert result["status"] == "failed"
    assert result["overall_confidence"] == 0.0


@pytest.mark.asyncio
async def test_extraction_llm_error_returns_failed(engine, schema):
    mock = MagicMock()
    mock.complete = AsyncMock(side_effect=RuntimeError("Groq API error"))
    mock.active_model = "llama-3.3-70b-versatile"

    with patch("src.extraction.extractor.get_model_router", return_value=mock), \
         patch("src.extraction.extractor.settings") as mock_settings:
        mock_settings.groq_model = "llama-3.3-70b-versatile"

        result = await engine.extract("some text", schema)

    assert result["status"] == "failed"
    assert result["overall_confidence"] == 0.0