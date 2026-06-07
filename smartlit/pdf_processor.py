"""PDF processing module using MinerU and other backends.

Supports multiple backends via the MarkdownConverter:
  - MinerU Cloud Agent API (no token, 10MB/20 pages)
  - MinerU Cloud v4 API (token required, 200MB/200 pages, batch support)
  - MinerU Local CLI (subprocess, requires magic-pdf in PATH)
  - MinerU Local Python API (requires magic-pdf package)
  - Microsoft markitdown (requires markitdown package)

This module provides backward-compatible PDFProcessor that delegates
to MarkdownConverter for the actual conversion work.
"""
from __future__ import annotations

import json
import time
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smartlit.utils.logger import setup_logger

logger: logging.Logger = setup_logger(__name__)


@dataclass
class ParseResult:
    """Structured result from document parsing."""
    content: str
    metadata: dict[str, Any]
    images: list[dict[str, Any]] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    raw_path: Path | None = None


class PDFProcessor:
    """Process PDF files and return structured results.

    Delegates to :class:`MarkdownConverter` for the actual conversion.
    Accepts legacy *backend* values for backward compatibility:

      ``cloud_agent`` (default), ``cloud_v4``, ``local_cli``,
      ``local_python``, ``markitdown``

    Also accepts legacy ``api_token`` parameter.
    """

    def __init__(
        self,
        output_dir: Path | str = "parsed_output",
        memory_limit_mb: int = 4096,
        backend: str = "cloud_agent",
        api_token: str | None = None,
        language: str = "ch",
        poll_timeout: int = 300,
        poll_interval: int = 5,
        # Extended params (from MinerUConfig)
        api_token_env: str = "MINERU_API_TOKEN",
        api_base_url: str = "https://mineru.net/api",
        model_version: str = "vlm",
        enable_ocr: bool = False,
        enable_formula: bool = True,
        local_cli_path: str = "magic-pdf",
        local_backend: str = "pipeline",
    ) -> None:
        from smartlit.markdown_converter import MarkdownConverter

        self.output_dir = Path(output_dir)
        self.backend = backend

        self._converter = MarkdownConverter(
            backend=backend,
            output_dir=output_dir,
            api_token=api_token,
            api_token_env=api_token_env,
            api_base_url=api_base_url,
            model_version=model_version,
            language=language,
            poll_timeout=poll_timeout,
            poll_interval=poll_interval,
            enable_ocr=enable_ocr,
            enable_formula=enable_formula,
            local_cli_path=local_cli_path,
            local_backend=local_backend,
            memory_limit_mb=memory_limit_mb,
        )

    def process(self, pdf_path: Path) -> ParseResult | None:
        """Parse a PDF file and return a ParseResult, or None on failure."""
        try:
            logger.info("Parsing: %s (backend=%s)", pdf_path.name, self.backend)
            result = self._converter.convert(pdf_path)
            if result is None:
                return None

            parse_result = ParseResult(
                content=result.markdown,
                metadata=result.metadata,
                images=result.images,
                tables=result.tables,
                raw_path=result.output_path,
            )

            # Also persist as JSON for backward compatibility
            output_file = self.output_dir / f"{pdf_path.stem}.json"
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "content": result.markdown,
                        "metadata": result.metadata,
                        "images": result.images,
                        "tables": result.tables,
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
            parse_result.raw_path = output_file

            logger.info("Parse complete: %s (%d chars)", pdf_path.name, len(parse_result.content))
            return parse_result
        except Exception:
            logger.exception("Failed to process PDF: %s", pdf_path)
            return None

    # ------------------------------------------------------------------
    # Legacy API kept for backward compatibility
    # ------------------------------------------------------------------

    def _run_mineru(self, pdf_path: Path) -> dict:
        """Legacy method — routes through MarkdownConverter."""
        result = self._converter.convert(pdf_path)
        if result is None:
            raise RuntimeError(f"Conversion failed for {pdf_path}")
        return {
            "content": result.markdown,
            "metadata": result.metadata,
            "images": result.images,
            "tables": result.tables,
        }

    @staticmethod
    def _parse_output(raw: dict) -> ParseResult:
        """Convert raw output dict into a ParseResult."""
        return ParseResult(
            content=raw.get("content", ""),
            metadata=raw.get("metadata", {}),
            images=raw.get("images", []),
            tables=raw.get("tables", []),
        )
