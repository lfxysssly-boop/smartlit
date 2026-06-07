"""Language and OCR auto-detection for SmartLit Phase 3.

Detects document language (Chinese/English/mixed) and whether OCR is needed,
by sampling text from the first few pages using PyMuPDF and langdetect.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smartlit.config import LanguageDetectorConfig
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.language_detector")

# Optional imports with guard
try:
    import fitz  # PyMuPDF
    HAS_PYMUPDF = True
except ImportError:
    fitz = None  # type: ignore[assignment]
    HAS_PYMUPDF = False

try:
    from langdetect import detect as _langdetect_detect, DetectorFactory
    DetectorFactory.seed = 0  # deterministic results
    HAS_LANGDETECT = True
except ImportError:
    _langdetect_detect = None  # type: ignore[assignment]
    HAS_LANGDETECT = False


@dataclass
class DetectionResult:
    """Result of language and OCR detection."""

    language: str  # "ch", "en", "ch+en", or the configured default
    needs_ocr: bool
    confidence: float  # 0.0-1.0
    chars_per_page: float
    printable_ratio: float
    details: dict[str, Any] = field(default_factory=dict)


# ---- Character classification helpers ----

_CJK_RANGES = (
    (0x4E00, 0x9FFF),    # CJK Unified Ideographs
    (0x3400, 0x4DBF),    # CJK Extension A
    (0xF900, 0xFAFF),    # CJK Compatibility Ideographs
    (0x20000, 0x2A6DF),  # CJK Extension B
)

_PRINTABLE_CATEGORIES = frozenset({
    "L", "M", "N", "P", "S", "Z", "Sc",
})


def _is_cjk(ch: str) -> bool:
    cp = ord(ch)
    return any(lo <= cp <= hi for lo, hi in _CJK_RANGES)


def _is_printable(ch: str) -> bool:
    """Check if character is printable (not control/null)."""
    if ch in ("\n", "\r", "\t", " "):
        return True
    cat = _get_category(ch)
    return cat[0] in _PRINTABLE_CATEGORIES if cat else False


def _get_category(ch: str) -> str:
    """Get unicode category, fallback for environments without unicodedata."""
    try:
        import unicodedata
        return unicodedata.category(ch)
    except Exception:
        return "Cn"


def _analyse_text(text: str) -> dict[str, float]:
    """Compute character statistics for a text block."""
    if not text:
        return {"total": 0, "cjk": 0, "latin": 0, "printable": 0, "printable_ratio": 0.0}

    total = len(text)
    cjk = sum(1 for ch in text if _is_cjk(ch))
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    printable = sum(1 for ch in text if _is_printable(ch))

    return {
        "total": total,
        "cjk": cjk,
        "latin": latin,
        "printable": printable,
        "printable_ratio": printable / total if total > 0 else 0.0,
        "cjk_ratio": cjk / total if total > 0 else 0.0,
        "latin_ratio": latin / total if total > 0 else 0.0,
    }


class LanguageDetector:
    """Detect document language and OCR requirements from a PDF.

    Usage::

        detector = LanguageDetector(LanguageDetectorConfig())
        result = detector.detect(Path("paper.pdf"))
        print(result.language, result.needs_ocr)
    """

    def __init__(self, config: LanguageDetectorConfig | None = None) -> None:
        self.config = config or LanguageDetectorConfig()

    # ---- Public API ----

    def detect(self, pdf_path: Path) -> DetectionResult:
        """Full detection: language + OCR need + statistics."""
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            logger.warning("PDF not found: %s, using defaults", pdf_path)
            return self._default_result("File not found")

        if not self.config.enabled:
            return self._default_result("Detection disabled")

        if not HAS_PYMUPDF:
            logger.warning("PyMuPDF not installed, cannot detect language/OCR")
            return self._default_result("PyMuPDF not available")

        try:
            return self._do_detect(pdf_path)
        except Exception:
            logger.exception("Language detection failed for %s", pdf_path)
            return self._default_result("Detection error")

    def detect_language(self, pdf_path: Path) -> str:
        """Convenience: return only the language string."""
        return self.detect(pdf_path).language

    def should_use_ocr(self, pdf_path: Path) -> bool:
        """Convenience: return only the OCR flag."""
        return self.detect(pdf_path).needs_ocr

    # ---- Internal ----

    def _do_detect(self, pdf_path: Path) -> DetectionResult:
        doc = fitz.open(str(pdf_path))
        try:
            pages_to_scan = min(self.config.sample_pages, len(doc))
            if pages_to_scan == 0:
                return self._default_result("Empty PDF")

            texts: list[str] = []
            for i in range(pages_to_scan):
                page = doc[i]
                texts.append(page.get_text())

            combined = "\n".join(texts)
            stats = _analyse_text(combined)

            chars_per_page = stats["total"] / pages_to_scan if pages_to_scan > 0 else 0.0
            printable_ratio = stats["printable_ratio"]

            # --- Language detection ---
            language = self._detect_language(combined, stats)

            # --- OCR detection ---
            needs_ocr = (
                chars_per_page < self.config.min_chars_per_page
                or printable_ratio < self.config.min_printable_ratio
            )

            # --- Confidence ---
            confidence = self._compute_confidence(stats, chars_per_page)

            return DetectionResult(
                language=language,
                needs_ocr=needs_ocr,
                confidence=confidence,
                chars_per_page=round(chars_per_page, 1),
                printable_ratio=round(printable_ratio, 4),
                details={
                    "pages_scanned": pages_to_scan,
                    "total_chars": stats["total"],
                    "cjk_chars": stats["cjk"],
                    "latin_chars": stats["latin"],
                    "cjk_ratio": round(stats.get("cjk_ratio", 0.0), 4),
                    "latin_ratio": round(stats.get("latin_ratio", 0.0), 4),
                },
            )
        finally:
            doc.close()

    def _detect_language(self, text: str, stats: dict[str, float]) -> str:
        """Determine language from character statistics and langdetect."""
        cjk_ratio = stats.get("cjk_ratio", 0.0)
        latin_ratio = stats.get("latin_ratio", 0.0)

        # Rule-based primary detection (fast, no external dependency)
        is_chinese = cjk_ratio > 0.3
        is_english = latin_ratio > 0.5

        if is_chinese and is_english:
            detected = "ch+en"
        elif is_chinese:
            detected = "ch"
        elif is_english:
            detected = "en"
        else:
            # Low signal - try langdetect if available
            detected = self._langdetect_fallback(text)
            if detected is None:
                detected = self.config.default_language

        return detected

    def _langdetect_fallback(self, text: str) -> str | None:
        """Use langdetect library as a fallback for ambiguous cases."""
        if not HAS_LANGDETECT:
            return None
        if len(text.strip()) < 10:
            return None
        try:
            code = _langdetect_detect(text)
            if code.startswith("zh"):
                return "ch"
            elif code == "en":
                return "en"
            return code
        except Exception:
            logger.debug("langdetect failed for text sample")
            return None

    def _compute_confidence(self, stats: dict[str, float], chars_per_page: float) -> float:
        """Estimate detection confidence 0.0-1.0."""
        if stats["total"] == 0:
            return 0.0

        # Higher text volume -> higher confidence
        volume_score = min(chars_per_page / 500.0, 1.0)

        # Higher printable ratio -> higher confidence
        pr = stats["printable_ratio"]
        pr_score = min(pr / 0.8, 1.0) if pr < 0.8 else 1.0

        # Dominant language ratio -> higher confidence
        dominant = max(stats.get("cjk_ratio", 0.0), stats.get("latin_ratio", 0.0))
        lang_score = min(dominant / 0.7, 1.0) if dominant < 0.7 else 1.0

        return round((volume_score * 0.3 + pr_score * 0.3 + lang_score * 0.4), 3)

    def _default_result(self, reason: str) -> DetectionResult:
        """Return a safe default result when detection is not possible."""
        return DetectionResult(
            language=self.config.default_language,
            needs_ocr=False,
            confidence=0.0,
            chars_per_page=0.0,
            printable_ratio=0.0,
            details={"reason": reason},
        )
