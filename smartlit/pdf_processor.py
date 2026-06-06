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
        """Execute MinerU CLI on the given PDF and return structured output.

        Uses subprocess to call: mineru -p <pdf> -o <output> -b pipeline
        Avoids Python import dependency chain issues.
        """
        import subprocess
        import json

        task_output = self.output_dir / pdf_path.stem
        task_output.mkdir(parents=True, exist_ok=True)

        cmd = [
            "mineru",
            "-p", str(pdf_path),
            "-o", str(task_output),
            "-b", "pipeline",
        ]
        logger.info("Running MinerU: %s", " ".join(cmd))

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
            encoding="utf-8",
            errors="replace",
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"MinerU failed (exit {result.returncode}): {result.stderr[:500]}"
            )

        # Read markdown output
        md_files = list(task_output.rglob("*.md"))
        content = ""
        if md_files:
            content = md_files[0].read_text(encoding="utf-8")

        # Read middle.json for metadata
        metadata: dict = {}
        middle_files = list(task_output.rglob("*_middle.json"))
        if middle_files:
            with open(middle_files[0], encoding="utf-8") as f:
                middle = json.load(f)
            metadata = {
                "pages": len(middle.get("pdf_info", [])),
                "source_file": str(pdf_path),
            }

        # Collect extracted images
        images: list[dict] = []
        images_dir = task_output / "images"
        if images_dir.exists():
            for img in images_dir.iterdir():
                images.append({"path": str(img), "name": img.name})

        # Collect content_list.json entries (tables, figures, etc.)
        tables: list[dict] = []
        cl_files = list(task_output.rglob("*_content_list.json"))
        if cl_files:
            with open(cl_files[0], encoding="utf-8") as f:
                content_list = json.load(f)
            for entry in content_list:
                if entry.get("type") == "table":
                    tables.append(entry)

        return {
            "content": content,
            "metadata": metadata,
            "images": images,
            "tables": tables,
        }

    @staticmethod
    def _parse_output(raw: dict) -> ParseResult:
        """Convert raw MinerU output dict into a ParseResult."""
        return ParseResult(
            content=raw.get("content", ""),
            metadata=raw.get("metadata", {}),
            images=raw.get("images", []),
            tables=raw.get("tables", []),
        )