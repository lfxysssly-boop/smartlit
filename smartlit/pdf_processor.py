"""PDF processing module using MinerU.

Wraps MinerU's magic-pdf tool for structured PDF extraction.
The _run_mineru method is a stub — tests should mock it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smartlit.utils.logger import setup_logger

logger: logging.Logger = setup_logger(__name__)


@dataclass
class ParseResult:
    """Structured result from MinerU PDF parsing."""

    content: str
    metadata: dict[str, Any]
    images: list[dict[str, Any]] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    raw_path: Path | None = None


class PDFProcessor:
    """Process PDF files via MinerU and return structured results."""

    def __init__(
        self,
        output_dir: Path,
        memory_limit_mb: int = 4096,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.memory_limit_mb = memory_limit_mb

    def process(self, pdf_path: Path) -> ParseResult | None:
        """Parse a PDF file and return a ParseResult, or None on failure."""
        try:
            raw = self._run_mineru(pdf_path)
            return self._parse_output(raw)
        except Exception:
            logger.exception("Failed to process PDF: %s", pdf_path)
            return None

    def _run_mineru(self, pdf_path: Path) -> dict:
        """Execute MinerU on the given PDF.

        This is intentionally a stub — concrete implementation depends on
        MinerU CLI/API integration.  Tests should mock this method.
        """
        raise NotImplementedError(
            "_run_mineru is a stub — override or mock in tests"
        )

    @staticmethod
    def _parse_output(raw: dict) -> ParseResult:
        """Convert raw MinerU output dict into a ParseResult."""
        return ParseResult(
            content=raw.get("content", ""),
            metadata=raw.get("metadata", {}),
            images=raw.get("images", []),
            tables=raw.get("tables", []),
        )