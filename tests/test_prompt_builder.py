"""Unit tests for the PromptBuilder."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.extraction.prompt_builder import PromptBuilder


def _full_prompt(*args, **kwargs) -> str:
    """Helper: concatenate system + user messages for simple assertions."""
    sys_msg, usr_msg = PromptBuilder.build_prompt(*args, **kwargs)
    return sys_msg + "\n" + usr_msg


def test_build_prompt_contains_schema_fields():
    schema_def = {
        "fields": [
            {"name": "vendor_name", "type": "string"},
            {"name": "total_amount", "type": "number"},
        ]
    }
    prompt = _full_prompt(schema_def, "Invoice text here", "invoice")

    assert "vendor_name" in prompt
    assert "total_amount" in prompt
    assert "Invoice text here" in prompt


def test_build_prompt_invoice_has_few_shot_examples():
    """Hardcoded example is used when schema field names match."""
    schema_def = {"fields": [
        {"name": "invoice_number", "type": "string"},
        {"name": "vendor_name", "type": "string"},
        {"name": "total_amount", "type": "number"},
    ]}
    prompt = _full_prompt(schema_def, "Some invoice text", "invoice")

    assert "EXAMPLE" in prompt
    assert "INV-" in prompt  # Invoice number appears in hardcoded examples


def test_build_prompt_mismatched_schema_generates_example():
    """When schema field names don't match the hardcoded example, generate a template."""
    schema_def = {"fields": [
        {"name": "seller", "type": "string"},
        {"name": "buyer", "type": "string"},
        {"name": "amount", "type": "number"},
    ]}
    prompt = _full_prompt(schema_def, "Some invoice text", "invoice")

    assert "EXAMPLE" in prompt
    # Should NOT contain hardcoded invoice example
    assert "INV-2024-0042" not in prompt
    # Should contain schema-aligned placeholder
    assert "seller" in prompt
    assert "buyer" in prompt


def test_build_prompt_contract_has_few_shot_examples():
    """Hardcoded example is used when schema field names match."""
    schema_def = {"fields": [
        {"name": "effective_date", "type": "date"},
        {"name": "party_one", "type": "string"},
        {"name": "party_two", "type": "string"},
    ]}
    prompt = _full_prompt(schema_def, "Contract text", "contract")

    assert "EXAMPLE" in prompt
    assert "AGREEMENT" in prompt


def test_build_prompt_unknown_type_uses_generated_example():
    schema_def = {"fields": [{"name": "value", "type": "string"}]}
    prompt = _full_prompt(schema_def, "Some document", "unknown_xyz")

    assert "EXAMPLE" in prompt
    assert "value" in prompt


def test_build_prompt_truncates_long_document():
    schema_def = {"fields": [{"name": "field", "type": "string"}]}
    long_text = "A" * 15_000

    prompt = _full_prompt(schema_def, long_text, "invoice")

    assert "truncated" in prompt.lower()
    assert "A" * 10_001 not in prompt


def test_build_prompt_includes_rules():
    schema_def = {"fields": [{"name": "x", "type": "string"}]}
    prompt = _full_prompt(schema_def, "Doc", "invoice")

    assert "N/A" in prompt
    assert "YYYY-MM-DD" in prompt


def test_build_prompt_returns_tuple():
    schema_def = {"fields": [{"name": "x", "type": "string"}]}
    result = PromptBuilder.build_prompt(schema_def, "Doc", "invoice")

    assert isinstance(result, tuple)
    assert len(result) == 2
    sys_msg, usr_msg = result
    assert "EXTRACTION SCHEMA" in sys_msg
    assert "DOCUMENT" in usr_msg


# ── Dynamic examples ────────────────────────────────────────────────────────


def test_build_prompt_with_dynamic_examples():
    """Dynamic examples should replace hardcoded ones."""
    schema_def = {"fields": [{"name": "vendor", "type": "string"}]}
    dynamic = [
        {
            "input_text": "CUSTOM INVOICE\nVendor: MyVendor\nTotal: $100",
            "expected_output": {"vendor": "MyVendor", "total": 100.0},
        }
    ]
    sys_msg, _ = PromptBuilder.build_prompt(
        schema_def, "Some text", "invoice", dynamic_examples=dynamic
    )

    # Dynamic example text should appear
    assert "CUSTOM INVOICE" in sys_msg
    assert "MyVendor" in sys_msg
    # Hardcoded invoice example should NOT appear
    assert "INV-2024-0042" not in sys_msg


def test_build_prompt_with_none_dynamic_examples_falls_back():
    """None dynamic_examples should fall back to hardcoded or generated examples."""
    schema_def = {"fields": [
        {"name": "invoice_number", "type": "string"},
        {"name": "vendor_name", "type": "string"},
        {"name": "total_amount", "type": "number"},
    ]}
    sys_msg, _ = PromptBuilder.build_prompt(
        schema_def, "Some text", "invoice", dynamic_examples=None
    )

    # Hardcoded invoice example should appear (field names match)
    assert "INV-2024-0042" in sys_msg


def test_build_prompt_with_empty_dynamic_examples_falls_back():
    """Empty list dynamic_examples should fall back to hardcoded or generated examples."""
    schema_def = {"fields": [
        {"name": "invoice_number", "type": "string"},
        {"name": "vendor_name", "type": "string"},
        {"name": "total_amount", "type": "number"},
    ]}
    sys_msg, _ = PromptBuilder.build_prompt(
        schema_def, "Some text", "invoice", dynamic_examples=[]
    )

    assert "INV-2024-0042" in sys_msg


def test_format_dynamic_examples():
    """_format_dynamic_examples should produce numbered EXAMPLE blocks."""
    samples = [
        {"input_text": "Doc A text", "expected_output": {"field": "value_a"}},
        {"input_text": "Doc B text", "expected_output": {"field": "value_b"}},
    ]
    result = PromptBuilder._format_dynamic_examples(samples)

    assert "### EXAMPLE 1" in result
    assert "### EXAMPLE 2" in result
    assert "Doc A text" in result
    assert "value_b" in result


@pytest.mark.asyncio
async def test_fetch_dynamic_examples_returns_none_on_no_samples():
    """Returns None when no matching TrainingSample rows exist."""
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_session.execute.return_value = mock_result
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    with patch("src.models.database.async_session_maker", return_value=mock_session):
        result = await PromptBuilder.fetch_dynamic_examples("invoice")
    assert result is None


@pytest.mark.asyncio
async def test_fetch_dynamic_examples_returns_samples():
    """Returns formatted sample dicts when matching rows exist."""
    sample = MagicMock()
    sample.input_text = "Invoice #123"
    sample.expected_output = {"vendor": "Acme"}

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [sample]
    mock_session.execute.return_value = mock_result
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)

    with patch("src.models.database.async_session_maker", return_value=mock_session):
        result = await PromptBuilder.fetch_dynamic_examples("invoice")

    assert result is not None
    assert len(result) == 1
    assert result[0]["input_text"] == "Invoice #123"
    assert result[0]["expected_output"] == {"vendor": "Acme"}


@pytest.mark.asyncio
async def test_fetch_dynamic_examples_returns_none_on_error():
    """Returns None (never raises) when DB query fails."""
    with patch(
        "src.models.database.async_session_maker",
        side_effect=Exception("DB down"),
    ):
        result = await PromptBuilder.fetch_dynamic_examples("invoice")
    assert result is None
