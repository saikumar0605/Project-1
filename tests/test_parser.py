"""Unit tests for the Docling-based document parser."""

import pytest
from unittest.mock import patch, MagicMock

from src.parsing.simple_parser import SimpleParser, ParsedDocument


@pytest.fixture
def parser():
    """Create a SimpleParser instance."""
    return SimpleParser()


def test_parse_text_file(parser, tmp_path):
    """Plain text files are read directly without Docling."""
    txt_file = tmp_path / "test.txt"
    txt_file.write_text("Hello, this is a test document.", encoding="utf-8")

    result = parser.parse(txt_file)

    assert isinstance(result, ParsedDocument)
    assert "test document" in result.full_text
    assert result.pages == 1
    assert result.processing_time_ms >= 0
    assert result.metadata["parser"] == "plaintext"


def test_parse_markdown_file(parser, tmp_path):
    """Markdown files are read directly without Docling."""
    md_file = tmp_path / "test.md"
    md_file.write_text("# Heading\n\nSome content here.", encoding="utf-8")

    result = parser.parse(md_file)

    assert isinstance(result, ParsedDocument)
    assert "Heading" in result.full_text
    assert result.metadata["parser"] == "plaintext"


def test_parse_unsupported_extension(parser, tmp_path):
    """Unsupported file types raise ValueError."""
    bad_file = tmp_path / "test.xyz"
    bad_file.write_text("data", encoding="utf-8")

    with pytest.raises(ValueError, match="Unsupported file type"):
        parser.parse(bad_file)


def test_parse_pdf_uses_pymupdf(parser, tmp_path):
    """PDF parsing uses PyMuPDF for fast text extraction."""
    pdf_file = tmp_path / "test.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 fake")

    mock_doc = MagicMock()
    mock_doc.__len__ = lambda self: 1
    mock_page = MagicMock()
    mock_page.get_text.return_value = "Invoice Total: $100"
    mock_doc.__iter__ = lambda self: iter([mock_page])
    mock_doc.close = MagicMock()

    with patch("src.parsing.simple_parser.fitz.open", return_value=mock_doc):
        result = parser.parse(pdf_file)

    assert isinstance(result, ParsedDocument)
    assert "Invoice" in result.full_text
    assert result.pages == 1
    assert result.metadata["parser"] == "pymupdf"


@pytest.mark.asyncio
async def test_aparse_text_file(parser, tmp_path):
    """Async parsing of text files uses aiofiles."""
    txt_file = tmp_path / "test.txt"
    txt_file.write_text("Async content test.", encoding="utf-8")

    result = await parser.aparse(txt_file)

    assert isinstance(result, ParsedDocument)
    assert "Async content" in result.full_text
    assert result.metadata["parser"] == "plaintext"
