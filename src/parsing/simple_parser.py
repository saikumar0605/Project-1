"""
Fast document parser using PyMuPDF for PDFs, Docling for DOCX,
and direct read for text files.

  PDF    → PyMuPDF (fitz) — fast text extraction, no ML models
  DOCX   → Docling DocumentConverter — Markdown with headings & tables
  TXT/MD → direct read
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field as datafield
from pathlib import Path
from typing import Any, Dict

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)

_PDF_EXTS = {".pdf"}
_DOCX_EXTS = {".docx"}
_TEXT_EXTS = {".txt", ".md"}

_MIN_CHARS_PER_PAGE = 50


@dataclass
class ParsedDocument:
    full_text: str
    metadata: Dict[str, Any] = datafield(default_factory=dict)
    processing_time_ms: int = 0
    pages: int = 1


class SimpleParser:
    """
    Fast document parser.
    - PDFs: PyMuPDF for direct text extraction (no ML models, near-instant).
    - DOCX: Docling converter (lightweight, native Word support).
    - TXT/MD: direct file read.
    """

    _docx_converter = None

    def parse(self, file_path: str | Path) -> ParsedDocument:
        path = Path(file_path)
        ext = path.suffix.lower()

        if ext in _PDF_EXTS:
            return self._parse_pdf(path)
        if ext in _DOCX_EXTS:
            return self._parse_docx(path)
        if ext in _TEXT_EXTS:
            return self._parse_text(path)

        raise ValueError(
            f"Unsupported file type '{ext}'. "
            f"Supported: {sorted(_PDF_EXTS | _DOCX_EXTS | _TEXT_EXTS)}"
        )

    # ── PDF (PyMuPDF — fast, no ML models) ────────────────────────────────────

    def _parse_pdf(self, path: Path) -> ParsedDocument:
        """Extract text from a PDF using PyMuPDF. Near-instant for text PDFs."""
        start = time.time()
        doc = fitz.open(str(path))
        pages = len(doc)

        page_texts = []
        for page in doc:
            page_texts.append(page.get_text())
        doc.close()

        full_text = "\n\n".join(page_texts)
        chars_per_page = len(full_text.strip()) / max(pages, 1)

        if chars_per_page < _MIN_CHARS_PER_PAGE:
            logger.warning(
                f"Low text density ({chars_per_page:.0f} chars/page) in '{path.name}'. "
                "This may be a scanned/image PDF — text extraction may be incomplete."
            )

        ms = int((time.time() - start) * 1000)
        logger.info(
            f"PDF parsed: pages={pages}, chars={len(full_text)}, "
            f"time={ms}ms, file={path.name}"
        )

        return ParsedDocument(
            full_text=full_text,
            metadata={"source_file": str(path), "parser": "pymupdf"},
            processing_time_ms=ms,
            pages=pages,
        )

    # ── DOCX (Docling — lightweight for Word files) ──────────────────────────

    @classmethod
    def _get_docx_converter(cls):
        """Lazy-load Docling converter for DOCX only (no heavy PDF models)."""
        if cls._docx_converter is None:
            from docling.document_converter import DocumentConverter
            from docling.datamodel.base_models import InputFormat

            cls._docx_converter = DocumentConverter(
                allowed_formats=[InputFormat.DOCX],
            )
            logger.info("Docling DOCX converter initialized")
        return cls._docx_converter

    def _parse_docx(self, path: Path) -> ParsedDocument:
        """Parse a DOCX file using Docling and export as Markdown."""
        start = time.time()

        converter = self._get_docx_converter()
        result = converter.convert(str(path))
        markdown = result.document.export_to_markdown()

        ms = int((time.time() - start) * 1000)
        logger.info(f"DOCX parsed: chars={len(markdown)}, time={ms}ms, file={path.name}")

        return ParsedDocument(
            full_text=markdown,
            metadata={"source_file": str(path), "parser": "docling"},
            processing_time_ms=ms,
            pages=1,
        )

    # ── Plain text / Markdown ─────────────────────────────────────────────────

    def _parse_text(self, path: Path) -> ParsedDocument:
        """Read a plain text or Markdown file directly."""
        start = time.time()
        text = path.read_text(encoding="utf-8", errors="replace")
        ms = int((time.time() - start) * 1000)
        logger.info(f"Text parsed: chars={len(text)}, time={ms}ms, file={path.name}")

        return ParsedDocument(
            full_text=text,
            metadata={"source_file": str(path), "parser": "plaintext"},
            processing_time_ms=ms,
            pages=1,
        )

    # ── Async entry point ─────────────────────────────────────────────────────

    async def aparse(self, file_path: str | Path) -> ParsedDocument:
        """
        Async version of parse().

        TXT/MD files use aiofiles for truly async I/O.
        PDF/DOCX use asyncio.to_thread (C-library parsers are sync).
        """
        path = Path(file_path)
        ext = path.suffix.lower()

        if ext in _TEXT_EXTS:
            return await self._aparse_text(path)
        return await asyncio.to_thread(self.parse, file_path)

    async def _aparse_text(self, path: Path) -> ParsedDocument:
        """Read a plain text or Markdown file using aiofiles."""
        import aiofiles

        start = time.time()
        async with aiofiles.open(path, encoding="utf-8", errors="replace") as f:
            text = await f.read()
        ms = int((time.time() - start) * 1000)
        logger.info(f"Text parsed (async): chars={len(text)}, time={ms}ms, file={path.name}")

        return ParsedDocument(
            full_text=text,
            metadata={"source_file": str(path), "parser": "plaintext"},
            processing_time_ms=ms,
            pages=1,
        )