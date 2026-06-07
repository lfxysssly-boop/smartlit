"""Tests for the quality_validator module (Phase 2.1 T1.1)."""

from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from smartlit.quality_validator import QualityValidator, ValidationConfig, ValidationReport


@pytest.fixture
def validator():
    return QualityValidator(ValidationConfig())


@pytest.fixture
def validator_disabled():
    return QualityValidator(ValidationConfig(enabled=False))


class TestValidationConfig:
    """Test ValidationConfig defaults."""

    def test_defaults(self):
        cfg = ValidationConfig()
        assert cfg.enabled is True
        assert cfg.min_pages == 1
        assert cfg.min_file_size_kb == 10
        assert cfg.text_sample_count == 3
        assert cfg.min_printable_ratio == 0.8

    def test_custom_values(self):
        cfg = ValidationConfig(min_pages=5, min_file_size_kb=50)
        assert cfg.min_pages == 5
        assert cfg.min_file_size_kb == 50


class TestValidationReport:
    """Test ValidationReport dataclass."""

    def test_default_state(self):
        report = ValidationReport()
        assert report.passed is False
        assert report.page_check is False
        assert report.size_check is False
        assert report.text_check is False
        assert report.details == {}
        assert report.issues == []

    def test_to_dict(self):
        report = ValidationReport(passed=True, page_check=True, size_check=True, text_check=True)
        d = report.to_dict()
        assert d["passed"] is True
        assert "page_check" in d
        assert "issues" in d


class TestQualityValidator:
    """Test suite for QualityValidator."""

    def test_disabled_passes_immediately(self, validator_disabled, tmp_path):
        """Disabled validation returns passed=True."""
        pdf = tmp_path / "test.pdf"
        pdf.write_bytes(b"%PDF-1.4 dummy")
        report = validator_disabled.validate(pdf)
        assert report.passed is True

    def test_nonexistent_file_fails(self, validator):
        """Non-existent file fails with appropriate issue."""
        report = validator.validate(Path("/nonexistent/test.pdf"))
        assert report.passed is False
        assert any("not found" in i for i in report.issues)

    @patch("smartlit.quality_validator.HAS_FITZ", False)
    def test_no_fitz_skips_page_and_text_checks(self, validator, tmp_path):
        """Without fitz, page and text checks pass by default."""
        pdf = tmp_path / "test.pdf"
        pdf.write_bytes(b"x" * 20000)  # > 10KB
        report = validator.validate(pdf)
        assert report.page_check is True
        assert report.text_check is True

    def test_file_too_small_fails(self, validator, tmp_path):
        """File below min_file_size_kb fails size check."""
        pdf = tmp_path / "tiny.pdf"
        pdf.write_bytes(b"x" * 100)  # < 10KB
        report = validator.validate(pdf)
        assert report.size_check is False
        assert any("too small" in i.lower() for i in report.issues)

    @patch("smartlit.quality_validator.HAS_FITZ", True)
    def test_page_count_zero_fails(self, validator, tmp_path):
        """PDF with 0 pages fails page check."""
        pdf = tmp_path / "empty.pdf"
        pdf.write_bytes(b"x" * 20000)

        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=0)
        mock_doc.close = MagicMock()

        with patch("smartlit.quality_validator.fitz") as mock_fitz:
            mock_fitz.open.return_value = mock_doc
            report = validator.validate(pdf)

        assert report.page_check is False

    @patch("smartlit.quality_validator.HAS_FITZ", True)
    def test_all_checks_pass(self, validator, tmp_path):
        """Valid PDF passes all checks."""
        pdf = tmp_path / "good.pdf"
        pdf.write_bytes(b"x" * 50000)

        mock_page = MagicMock()
        mock_page.get_text.return_value = "This is a good PDF with enough text content for validation."

        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=3)
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)
        mock_doc.close = MagicMock()

        with patch("smartlit.quality_validator.fitz") as mock_fitz:
            mock_fitz.open.return_value = mock_doc
            report = validator.validate(pdf)

        assert report.passed is True
        assert report.page_check is True
        assert report.size_check is True
        assert report.text_check is True

    @patch("smartlit.quality_validator.HAS_FITZ", True)
    def test_source_page_mismatch_fails(self, validator, tmp_path):
        """Page count less than source fails page check."""
        pdf = tmp_path / "truncated.pdf"
        pdf.write_bytes(b"x" * 50000)
        source = tmp_path / "source.pdf"
        source.write_bytes(b"x" * 50000)

        mock_doc_pdf = MagicMock()
        mock_doc_pdf.__len__ = MagicMock(return_value=2)
        mock_doc_pdf.close = MagicMock()

        mock_doc_source = MagicMock()
        mock_doc_source.__len__ = MagicMock(return_value=10)
        mock_doc_source.close = MagicMock()

        with patch("smartlit.quality_validator.fitz") as mock_fitz:
            mock_fitz.open.side_effect = [mock_doc_pdf, mock_doc_source]
            report = validator.validate(pdf, source_path=source)

        assert report.page_check is False
        assert any("mismatch" in i for i in report.issues)

    @patch("smartlit.quality_validator.HAS_FITZ", True)
    def test_text_quality_too_low_fails(self, validator, tmp_path):
        """PDF with garbled text fails text check."""
        pdf = tmp_path / "garbled.pdf"
        pdf.write_bytes(b"x" * 50000)

        mock_page = MagicMock()
        mock_page.get_text.return_value = "\x00\x01\x02\x03\x04\x05"

        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=1)
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)
        mock_doc.close = MagicMock()

        with patch("smartlit.quality_validator.fitz") as mock_fitz:
            mock_fitz.open.return_value = mock_doc
            report = validator.validate(pdf)

        assert report.text_check is False

    def test_get_sample_indices_single_page(self, validator):
        """Single page returns [0]."""
        indices = validator._get_sample_indices(1)
        assert indices == [0]

    def test_get_sample_indices_two_pages(self, validator):
        """Two pages returns [0, 1]."""
        indices = validator._get_sample_indices(2)
        assert indices == [0, 1]

    def test_get_sample_indices_many_pages(self, validator):
        """Many pages returns first, middle, last."""
        indices = validator._get_sample_indices(100)
        assert indices == [0, 50, 99]

    def test_get_sample_indices_dedup(self, validator):
        """Deduplicates when middle == first or last."""
        indices = validator._get_sample_indices(3)
        assert len(indices) == len(set(indices))
