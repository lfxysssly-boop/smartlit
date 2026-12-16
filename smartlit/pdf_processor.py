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

# Per-backend file size (MB) and page count limits
# (hard_limit, soft_limit) — hard: block, soft: warn
_BACKEND_LIMITS: dict[str, dict[str, tuple[int | None, int | None]]] = {
    "cloud_agent": {"size_mb": (10, 8), "pages": (20, 15)},
    "cloud_v4":    {"size_mb": (200, 150), "pages": (200, 150)},
    "local_cli":   {"size_mb": (None, 500), "pages": (None, 500)},
    "local_python": {"size_mb": (None, 500), "pages": (None, 500)},
    "markitdown":  {"size_mb": (50, 30), "pages": (None, None)},
}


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

      ``cloud_agent`` (opt-in), ``cloud_v4``, ``local_cli``,
      ``local_python``, ``markitdown`` (default)

    Also accepts legacy ``api_token`` parameter.
    """

    def __init__(
        self,
        output_dir: Path | str = "parsed_output",
        memory_limit_mb: int = 4096,
        backend: str = "markitdown",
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
        # Phase 3: Enhanced params
        auto_fallback: bool = True,
        preferred_backend_for_office: str = "markitdown",
        max_pages: int = 200,
        max_file_size_mb: int = 200,
        allow_cloud_upload: bool = False,
    ) -> None:
        from smartlit.markdown_converter import MarkdownConverter

        self.output_dir = Path(output_dir)
        self.backend = backend
        self.max_pages = max_pages
        self.max_file_size_mb = max_file_size_mb

        self._converter = MarkdownConverter(
            backend=backend,
            allow_cloud_upload=allow_cloud_upload,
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
            auto_fallback=auto_fallback,
            preferred_backend_for_office=preferred_backend_for_office,
            max_pages=max_pages,
            max_file_size_mb=max_file_size_mb,
        )

    def process(self, pdf_path: Path) -> ParseResult | None:
        """Parse a PDF file and return a ParseResult, or None on failure.

        Phase 3: Includes pre-checks for file size and page count.
        """
        try:
            # Phase 3: Pre-checks
            if not self._precheck(pdf_path):
                return None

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

    def _precheck(self, pdf_path: Path) -> bool:
        """Pre-check file size and page count before conversion."""
        # File size check
        try:
            size_mb = pdf_path.stat().st_size / (1024 * 1024)
            if size_mb > self.max_file_size_mb:
                logger.error("File too large: %.1f MB (limit: %d MB) for %s",
                             size_mb, self.max_file_size_mb, pdf_path.name)
                return False
        except OSError as exc:
            logger.warning("PDF processing OSError: %s", exc)

        # Page count check (PDF only)
        if pdf_path.suffix.lower() == ".pdf":
            try:
                import fitz
                doc = fitz.open(str(pdf_path))
                pages = len(doc)
                doc.close()
                if pages > self.max_pages:
                    logger.error("PDF has %d pages (limit: %d) for %s",
                                 pages, self.max_pages, pdf_path.name)
                    return False
            except ImportError:
                logger.debug("PyMuPDF not available for page count check")
            except Exception:
                logger.debug("Could not check page count for %s", pdf_path.name)

        return True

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
