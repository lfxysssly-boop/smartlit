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
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smartlit.utils.logger import setup_logger

logger: logging.Logger = setup_logger(__name__)

_OCR_DPI = 150
_MAX_OCR_PIXELS = 16_000_000


class _LocalOcrError(RuntimeError):
    """The explicitly selected local OCR path could not read a source page."""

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
    source_pdf: Path | None = None
    page_texts: list[dict[str, Any]] = field(default_factory=list)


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
        # A detector may toggle the converter's MinerU flag after construction.
        # That is not the user's opt-in to local OCR with MarkItDown.
        self._local_ocr = bool(enable_ocr and backend == "markitdown")
        self._ocr_language = os.environ.get("SMARTLIT_OCR_LANGUAGE") or {
            "ch": "chi_sim+eng",
            "en": "eng",
        }.get(language, language)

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

    def process(
        self,
        pdf_path: Path,
        *,
        source_pdf: Path | None = None,
        output_id: str | None = None,
    ) -> ParseResult | None:
        """Parse a PDF, keeping evidence from its original physical pages."""
        pdf_path = Path(pdf_path)
        if output_id is not None and not output_id.isalnum():
            raise ValueError("Parsing output ID must be alphanumeric")
        try:
            # Phase 3: Pre-checks
            if not self._precheck(pdf_path):
                return None

            logger.info("Parsing: %s (backend=%s)", pdf_path.name, self.backend)
            result = self._converter.convert(pdf_path, output_id=output_id)
            if result is None:
                return None

            source = Path(source_pdf or pdf_path).resolve()
            page_count, page_texts = self._read_source_pages(source)
            metadata = dict(result.metadata)
            if page_count:
                metadata["pages"] = page_count
            content = result.markdown
            ocr_pages = [row for row in page_texts if row.get("text_source") == "ocr"]
            if ocr_pages:
                metadata.update(
                    ocr_engine="tesseract", ocr_language=self._ocr_language,
                    ocr_pages=[row["page"] for row in ocr_pages],
                )
            if not content.strip():
                content = self._page_markdown(page_texts)
            elif ocr_pages:
                content = f"{content.rstrip()}\n\n{self._page_markdown(ocr_pages)}"
            if not content.strip():
                logger.warning("No readable text in %s; a scanned PDF may require local OCR", pdf_path.name)
                return None
            if result.output_path and content != result.markdown:
                result.output_path.write_text(content, encoding="utf-8")
            parse_result = ParseResult(
                content=content,
                metadata=metadata,
                images=result.images,
                tables=result.tables,
                raw_path=result.output_path,
                source_pdf=source if page_count else None,
                page_texts=page_texts,
            )

            # Use the record ID for pipeline outputs to avoid basename collisions.
            output_file = self.output_dir / f"{output_id or pdf_path.stem}.json"
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "content": parse_result.content,
                        "metadata": parse_result.metadata,
                        "images": result.images,
                        "tables": result.tables,
                        "source_pdf": str(parse_result.source_pdf) if parse_result.source_pdf else None,
                        "page_texts": parse_result.page_texts,
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
            parse_result.raw_path = output_file

            logger.info("Parse complete: %s (%d chars)", pdf_path.name, len(parse_result.content))
            return parse_result
        except _LocalOcrError as exc:
            logger.warning("Local OCR did not complete for %s: %s", pdf_path.name, exc)
            return None
        except Exception:
            logger.exception("Failed to process PDF: %s", pdf_path)
            return None

    @staticmethod
    def _page_markdown(rows: list[dict[str, Any]]) -> str:
        sections = []
        for row in rows:
            label = "OCR, " if row.get("text_source") == "ocr" else ""
            sections.append(f"## {label}PDF page {row['page']}\n\n{row['text']}")
        return "\n\n".join(sections)

    def _read_source_pages(self, path: Path) -> tuple[int, list[dict[str, Any]]]:
        """Read original physical pages; OCR only explicitly selected raster pages."""
        try:
            import fitz

            if path.suffix.lower() != ".pdf" or path.stat().st_size > self.max_file_size_mb * 1024 * 1024:
                return 0, []
            with fitz.open(path) as document:
                total = len(document)
                if not document.is_pdf or total > self.max_pages or document.needs_pass:
                    return 0, []
                pages = []
                tessdata = None
                for i, page in enumerate(document, start=1):
                    text = page.get_text(sort=True).strip()
                    if text:
                        pages.append({"page": i, "text": text})
                    elif self._local_ocr and page.get_image_info():
                        if tessdata is None:
                            tessdata = self._tessdata(fitz)
                        image_size = page.rect.width * page.rect.height * (_OCR_DPI / 72) ** 2
                        if not 0 < image_size <= _MAX_OCR_PIXELS:
                            raise _LocalOcrError(f"PDF page {i} exceeds the local OCR raster limit")
                        try:
                            text_page = page.get_textpage_ocr(
                                language=self._ocr_language, dpi=_OCR_DPI, full=True, tessdata=tessdata,
                            )
                            text = page.get_text(textpage=text_page, sort=True).strip()
                        except Exception as exc:
                            raise _LocalOcrError(f"Tesseract could not read PDF page {i}") from exc
                        if text:
                            pages.append({"page": i, "text": text, "text_source": "ocr"})
                return total, pages
        except _LocalOcrError:
            raise
        except Exception:
            logger.debug("Source page evidence unavailable for %s", path, exc_info=True)
            return 0, []

    def _tessdata(self, fitz: Any) -> str:
        languages = self._ocr_language.split("+")
        if any(not re.fullmatch(r"[a-zA-Z0-9_-]+", code) for code in languages):
            raise _LocalOcrError("Review engine language codes in SMARTLIT_OCR_LANGUAGE")
        try:
            configured = os.environ.get("TESSDATA_PREFIX")
            folder = Path(configured or fitz.get_tessdata())
            if not all((folder / f"{code}.traineddata").is_file() for code in languages):
                raise ValueError("Missing configured traineddata")
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as exc:
            raise _LocalOcrError(
                "OCR language data is unavailable; set TESSDATA_PREFIX to the installed tessdata directory"
            ) from exc
        return str(folder)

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
