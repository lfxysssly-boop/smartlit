"""Tests for language_detector.py (Phase 3 T3.3)."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from smartlit.config import LanguageDetectorConfig
from smartlit.language_detector import (
    DetectionResult,
    LanguageDetector,
    _analyse_text,
    _is_cjk,
    _is_printable,
)


# =====================================================================
# Unit helpers
# =====================================================================

class TestCharacterHelpers:
    def test_is_cjk_chinese_char(self):
        assert _is_cjk("\u4e2d")
        assert _is_cjk("\u6587")

    def test_is_cjk_latin_char(self):
        assert not _is_cjk("A")
        assert not _is_cjk("z")
        assert not _is_cjk("0")

    def test_is_printable_ascii(self):
        assert _is_printable("A")
        assert _is_printable(" ")
        assert _is_printable("\n")
        assert _is_printable("\t")

    def test_analyse_text_empty(self):
        stats = _analyse_text("")
        assert stats["total"] == 0
        assert stats["printable_ratio"] == 0.0

    def test_analyse_text_chinese(self):
        text = "\u4e2d\u6587\u6d4b\u8bd5" * 10
        stats = _analyse_text(text)
        assert stats["total"] == 40
        assert stats["cjk"] == 40
        assert stats["cjk_ratio"] == 1.0
        assert stats["latin"] == 0

    def test_analyse_text_english(self):
        text = "Hello World " * 10
        stats = _analyse_text(text)
        assert stats["total"] > 0
        assert stats["latin"] > 0
        assert stats["cjk"] == 0

    def test_analyse_text_mixed(self):
        text = "\u4e2d\u6587 Hello \u6d4b\u8bd5 World"
        stats = _analyse_text(text)
        assert stats["cjk"] > 0
        assert stats["latin"] > 0


# =====================================================================
# DetectionResult
# =====================================================================

class TestDetectionResult:
    def test_creation(self):
        r = DetectionResult(
            language="ch", needs_ocr=False, confidence=0.9,
            chars_per_page=200.0, printable_ratio=0.8,
        )
        assert r.language == "ch"
        assert r.needs_ocr is False
        assert r.confidence == 0.9
        assert r.details == {}

    def test_with_details(self):
        r = DetectionResult(
            language="en", needs_ocr=True, confidence=0.5,
            chars_per_page=10.0, printable_ratio=0.1,
            details={"reason": "test"},
        )
        assert r.details["reason"] == "test"


# =====================================================================
# LanguageDetectorConfig
# =====================================================================

class TestLanguageDetectorConfig:
    def test_defaults(self):
        c = LanguageDetectorConfig()
        assert c.enabled is True
        assert c.sample_pages == 3
        assert c.min_chars_per_page == 50
        assert c.min_printable_ratio == 0.3
        assert c.default_language == "ch"

    def test_custom(self):
        c = LanguageDetectorConfig(enabled=False, sample_pages=5, default_language="en")
        assert c.enabled is False
        assert c.sample_pages == 5
        assert c.default_language == "en"


# =====================================================================
# LanguageDetector
# =====================================================================

class TestLanguageDetector:
    def test_disabled_returns_default(self, tmp_path):
        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF-1.4")
        config = LanguageDetectorConfig(enabled=False)
        det = LanguageDetector(config)
        result = det.detect(f)
        assert result.language == "ch"
        assert result.needs_ocr is False
        assert result.confidence == 0.0

    def test_nonexistent_file_returns_default(self):
        det = LanguageDetector()
        result = det.detect(Path("nonexistent.pdf"))
        assert result.language == "ch"
        assert result.needs_ocr is False
        assert result.details.get("reason") == "File not found"

    @patch("smartlit.language_detector.HAS_PYMUPDF", False)
    def test_no_pymupdf_returns_default(self, tmp_path):
        f = tmp_path / "some.pdf"
        f.write_bytes(b"%PDF-1.4")
        det = LanguageDetector()
        result = det.detect(f)
        assert result.confidence == 0.0
        assert result.details.get("reason") == "PyMuPDF not available"

    @patch("smartlit.language_detector.HAS_PYMUPDF", True)
    @patch("smartlit.language_detector.fitz")
    def test_detect_chinese_pdf(self, mock_fitz, tmp_path):
        f = tmp_path / "chinese.pdf"
        f.write_bytes(b"%PDF-1.4")
        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=3)
        mock_page = MagicMock()
        mock_page.get_text.return_value = "\u8fd9\u662f\u4e00\u7bc7\u4e2d\u6587\u8bba\u6587\u7684\u6458\u8981\u90e8\u5206\uff0c\u5305\u542b\u4e86\u5927\u91cf\u7684\u4e2d\u6587\u5b57\u7b26\u7528\u4e8e\u6d4b\u8bd5\u8bed\u8a00\u68c0\u6d4b\u529f\u80fd\u3002" * 5
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)
        mock_fitz.open.return_value = mock_doc

        det = LanguageDetector()
        result = det.detect(f)
        assert result.language == "ch"
        assert result.confidence > 0
        mock_doc.close.assert_called_once()

    @patch("smartlit.language_detector.HAS_PYMUPDF", True)
    @patch("smartlit.language_detector.fitz")
    def test_detect_english_pdf(self, mock_fitz, tmp_path):
        f = tmp_path / "english.pdf"
        f.write_bytes(b"%PDF-1.4")
        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=3)
        mock_page = MagicMock()
        mock_page.get_text.return_value = "This is an English abstract for testing language detection. " * 20
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)
        mock_fitz.open.return_value = mock_doc

        det = LanguageDetector()
        result = det.detect(f)
        assert result.language == "en"
        mock_doc.close.assert_called_once()

    @patch("smartlit.language_detector.HAS_PYMUPDF", True)
    @patch("smartlit.language_detector.fitz")
    def test_detect_needs_ocr_low_text(self, mock_fitz, tmp_path):
        f = tmp_path / "scanned.pdf"
        f.write_bytes(b"%PDF-1.4")
        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=3)
        mock_page = MagicMock()
        mock_page.get_text.return_value = "Hi"
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)
        mock_fitz.open.return_value = mock_doc

        det = LanguageDetector()
        result = det.detect(f)
        assert result.needs_ocr is True
        assert result.chars_per_page < 50

    @patch("smartlit.language_detector.HAS_PYMUPDF", True)
    @patch("smartlit.language_detector.fitz")
    def test_detect_empty_pdf(self, mock_fitz, tmp_path):
        f = tmp_path / "empty.pdf"
        f.write_bytes(b"%PDF-1.4")
        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=0)
        mock_fitz.open.return_value = mock_doc

        det = LanguageDetector()
        result = det.detect(f)
        assert result.language == "ch"
        assert result.details.get("reason") == "Empty PDF"

    @patch("smartlit.language_detector.HAS_PYMUPDF", True)
    @patch("smartlit.language_detector.fitz")
    def test_detect_exception_returns_default(self, mock_fitz, tmp_path):
        f = tmp_path / "corrupt.pdf"
        f.write_bytes(b"%PDF-1.4")
        mock_fitz.open.side_effect = RuntimeError("corrupt")

        det = LanguageDetector()
        result = det.detect(f)
        assert result.language == "ch"
        assert result.confidence == 0.0

    @patch("smartlit.language_detector.HAS_PYMUPDF", True)
    @patch("smartlit.language_detector.fitz")
    def test_detect_language_convenience(self, mock_fitz, tmp_path):
        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF-1.4")
        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=1)
        mock_page = MagicMock()
        mock_page.get_text.return_value = "Hello World " * 20
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)
        mock_fitz.open.return_value = mock_doc

        det = LanguageDetector()
        lang = det.detect_language(f)
        assert lang == "en"

    @patch("smartlit.language_detector.HAS_PYMUPDF", True)
    @patch("smartlit.language_detector.fitz")
    def test_should_use_ocr_convenience(self, mock_fitz, tmp_path):
        f = tmp_path / "scanned.pdf"
        f.write_bytes(b"%PDF-1.4")
        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=1)
        mock_page = MagicMock()
        mock_page.get_text.return_value = ""
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)
        mock_fitz.open.return_value = mock_doc

        det = LanguageDetector()
        assert det.should_use_ocr(f) is True

    @patch("smartlit.language_detector.HAS_PYMUPDF", True)
    @patch("smartlit.language_detector.fitz")
    def test_sample_pages_limit(self, mock_fitz, tmp_path):
        f = tmp_path / "big.pdf"
        f.write_bytes(b"%PDF-1.4")
        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=100)
        mock_page = MagicMock()
        mock_page.get_text.return_value = "Test content " * 20
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)
        mock_fitz.open.return_value = mock_doc

        config = LanguageDetectorConfig(sample_pages=2)
        det = LanguageDetector(config)
        det.detect(f)
        assert mock_doc.__getitem__.call_count == 2

    def test_default_result_has_correct_structure(self):
        det = LanguageDetector()
        result = det._default_result("test reason")
        assert result.language == "ch"
        assert result.needs_ocr is False
        assert result.confidence == 0.0
        assert result.details["reason"] == "test reason"

    @patch("smartlit.language_detector.HAS_LANGDETECT", False)
    def test_langdetect_fallback_unavailable(self):
        det = LanguageDetector()
        result = det._langdetect_fallback("some text")
        assert result is None
