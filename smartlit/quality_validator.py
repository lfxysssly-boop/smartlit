"""Post-conversion quality validation for SmartLit (Phase 2.1 T1.1).

Three-tier validation after format conversion, before PDF cleaning:
1. Page count check (source metadata vs output)
2. File size check (minimum threshold)
3. Text quality check (printable character ratio)

Files that fail all tiers are flagged for manual processing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.quality_validator")

# Optional fitz (PyMuPDF) import
try:
    import fitz  # PyMuPDF

    HAS_FITZ = True
except ImportError:
    fitz = None  # type: ignore[assignment]
    HAS_FITZ = False


class ValidationConfig(BaseModel):
    """Configuration for quality validation."""

    enabled: bool = True
    min_pages: int = 1
    min_file_size_kb: int = 10
    text_sample_count: int = 3
    min_printable_ratio: float = 0.8


@dataclass
class ValidationReport:
    """Result of post-conversion quality validation."""

    passed: bool = False
    page_check: bool = False
    size_check: bool = False
    text_check: bool = False
    details: dict[str, Any] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "page_check": self.page_check,
            "size_check": self.size_check,
            "text_check": self.text_check,
            "details": self.details,
            "issues": self.issues,
        }


class QualityValidator:
    """Validates converted PDFs against quality thresholds.

    Used between format conversion and PDF cleaning to catch bad conversions
    early and trigger degradation to the next tier.
    """

    def __init__(self, config: ValidationConfig | None = None) -> None:
        self.config = config or ValidationConfig()

    def validate(
        self, pdf_path: Path, source_path: Path | None = None
    ) -> ValidationReport:
        """Run all three validation checks on a converted PDF."""
        report = ValidationReport()

        if not self.config.enabled:
            report.passed = True
            return report

        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            report.issues.append("PDF file not found: %s" % pdf_path)
            return report

        # Check 1: page count
        self._check_page_count(pdf_path, source_path, report)

        # Check 2: file size
        self._check_file_size(pdf_path, report)

        # Check 3: text quality
        self._check_text_quality(pdf_path, report)

        # Overall pass: all three checks must pass
        report.passed = report.page_check and report.size_check and report.text_check

        if not report.passed:
            logger.warning(
                "Quality validation failed for %s: issues=%s", pdf_path, report.issues
            )
        else:
            logger.info("Quality validation passed for %s", pdf_path)

        return report

    def _check_page_count(
        self, pdf_path: Path, source_path: Path | None, report: ValidationReport,
    ) -> None:
        """Validate page count. Priority: source metadata > fallback."""
        if not HAS_FITZ:
            report.page_check = True
            report.details["page_count"] = "skipped (no fitz)"
            return

        try:
            doc = fitz.open(str(pdf_path))
            pdf_pages = len(doc)
            doc.close()
        except Exception as e:
            report.issues.append("Cannot read PDF pages: %s" % e)
            report.details["page_count"] = 0
            return

        report.details["page_count"] = pdf_pages

        source_pages = self._get_source_page_count(source_path) if source_path else None
        if source_pages is not None and source_pages > 0:
            if pdf_pages < source_pages:
                report.issues.append(
                    "Page count mismatch: source=%d, pdf=%d" % (source_pages, pdf_pages)
                )
                report.page_check = False
                return

        if pdf_pages < self.config.min_pages:
            report.issues.append(
                "PDF has %d pages, minimum is %d" % (pdf_pages, self.config.min_pages)
            )
            report.page_check = False
            return

        report.page_check = True

    def _get_source_page_count(self, source_path: Path) -> int | None:
        """Try to extract page count from source file metadata."""
        if source_path is None:
            return None
        source_path = Path(source_path)
        if not source_path.exists():
            return None

        ext = source_path.suffix.lower()
        if ext == ".pdf" and HAS_FITZ:
            try:
                doc = fitz.open(str(source_path))
                count = len(doc)
                doc.close()
                return count
            except Exception as exc:
                logger.warning("Quality check failed: %s", exc, exc_info=True)

        if ext == ".docx":
            try:
                from docx import Document as DocxDocument
                doc = DocxDocument(str(source_path))
                para_count = len(doc.paragraphs)
                return max(1, para_count // 40) if para_count > 0 else None
            except Exception as exc:
                logger.warning("Quality check failed: %s", exc, exc_info=True)

        return None

    def _check_file_size(self, pdf_path: Path, report: ValidationReport) -> None:
        """Validate that the PDF is not too small (empty/stub)."""
        try:
            size_bytes = pdf_path.stat().st_size
            size_kb = size_bytes / 1024
            report.details["file_size_kb"] = round(size_kb, 1)

            if size_kb < self.config.min_file_size_kb:
                report.issues.append(
                    "File too small: %.1fKB < %dKB"
                    % (size_kb, self.config.min_file_size_kb)
                )
                report.size_check = False
            else:
                report.size_check = True
        except Exception as e:
            report.issues.append("Cannot check file size: %s" % e)
            report.size_check = False

    def _check_text_quality(self, pdf_path: Path, report: ValidationReport) -> None:
        """Sample pages and check printable character ratio."""
        if not HAS_FITZ:
            report.text_check = True
            report.details["text_quality"] = "skipped (no fitz)"
            return

        try:
            doc = fitz.open(str(pdf_path))
            total_pages = len(doc)

            if total_pages == 0:
                report.issues.append("PDF has 0 pages")
                report.text_check = False
                doc.close()
                return

            sample_indices = self._get_sample_indices(total_pages)
            ratios: list[float] = []

            for idx in sample_indices:
                page = doc[idx]
                text = page.get_text()
                if not text:
                    ratios.append(0.0)
                    continue
                printable = sum(1 for c in text if c.isprintable() or c in "\n\r\t")
                ratio = printable / len(text) if text else 0.0
                ratios.append(ratio)

            doc.close()

            avg_ratio = sum(ratios) / len(ratios) if ratios else 0.0
            report.details["printable_ratios"] = [round(r, 3) for r in ratios]
            report.details["avg_printable_ratio"] = round(avg_ratio, 3)

            if avg_ratio < self.config.min_printable_ratio:
                report.issues.append(
                    "Text quality too low: %.1f%% < %.0f%%"
                    % (avg_ratio * 100, self.config.min_printable_ratio * 100)
                )
                report.text_check = False
            else:
                report.text_check = True

        except Exception as e:
            report.issues.append("Cannot check text quality: %s" % e)
            report.text_check = False

    def _get_sample_indices(self, total_pages: int) -> list[int]:
        """Return page indices to sample: first, middle, last."""
        count = min(self.config.text_sample_count, total_pages)
        if count <= 0:
            return []
        if total_pages == 1:
            return [0]
        if total_pages == 2:
            return [0, 1]
        indices = [0, total_pages // 2, total_pages - 1]
        seen: set[int] = set()
        result: list[int] = []
        for idx in indices:
            if idx not in seen:
                seen.add(idx)
                result.append(idx)
        return result[:count]
