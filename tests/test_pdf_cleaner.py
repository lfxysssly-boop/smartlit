"""Tests for the PDF cleaner module."""

from pathlib import Path
from unittest.mock import patch, MagicMock, PropertyMock

import pytest

from smartlit.config import CleanerConfig


@pytest.fixture
def cleaner_config(tmp_path):
    """Create a CleanerConfig with temp output directory."""
    return CleanerConfig(enabled=True, watermark_level=0, remove_metadata=True, output_dir=str(tmp_path / "cleaned"))


@pytest.fixture
def mock_page():
    """Create a mock PDF page."""
    page = MagicMock()
    page.get.return_value = 0  # No rotation by default
    page.__contains__ = lambda self, key: False
    page.__getitem__ = lambda self, key: MagicMock()
    return page


@pytest.fixture
def mock_reader(mock_page):
    """Create a mock PdfReader."""
    reader = MagicMock()
    reader.is_encrypted = False
    reader.metadata = {"/Author": "Test Author", "/Creator": "Test Creator"}
    reader.pages = [mock_page]
    reader.__iter__ = lambda self: iter([mock_page])
    return reader


@pytest.fixture
def mock_writer():
    """Create a mock PdfWriter."""
    writer = MagicMock()
    writer.pages = []
    return writer


class TestPDFCleaner:
    """Test suite for PDFCleaner."""

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfWriter")
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_clean_success(self, mock_pdf_reader, mock_pdf_writer, mock_reader, mock_writer, cleaner_config, tmp_path):
        """Clean returns output path for valid PDF."""
        from smartlit.pdf_cleaner import PDFCleaner

        mock_pdf_reader.return_value = mock_reader
        mock_pdf_writer.return_value = mock_writer

        # Create a dummy PDF file
        pdf_path = tmp_path / "test.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is not None
        assert result.exists()
        mock_writer.write.assert_called_once()

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfWriter")
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_password_protected_empty_password(self, mock_pdf_reader, mock_pdf_writer, mock_reader, mock_writer, cleaner_config, tmp_path):
        """Encrypted PDF with empty password is decrypted successfully."""
        from smartlit.pdf_cleaner import PDFCleaner

        mock_reader.is_encrypted = True
        mock_reader.decrypt.return_value = 1  # 1 = user password matched
        mock_pdf_reader.return_value = mock_reader
        mock_pdf_writer.return_value = mock_writer

        pdf_path = tmp_path / "encrypted.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 encrypted")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is not None
        mock_reader.decrypt.assert_called_once_with("")

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_password_protected_requires_password(self, mock_pdf_reader, mock_reader, cleaner_config, tmp_path):
        """Encrypted PDF requiring real password returns None."""
        from smartlit.pdf_cleaner import PDFCleaner

        mock_reader.is_encrypted = True
        mock_reader.decrypt.return_value = 0  # 0 = wrong password
        mock_pdf_reader.return_value = mock_reader

        pdf_path = tmp_path / "locked.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 locked")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is None

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfWriter")
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_rotation_correction(self, mock_pdf_reader, mock_pdf_writer, mock_writer, cleaner_config, tmp_path):
        """Pages with non-zero rotation are corrected."""
        from smartlit.pdf_cleaner import PDFCleaner

        # Create a page with 90-degree rotation
        rotated_page = MagicMock()
        rotated_page.get.return_value = 90
        rotated_page.__contains__ = lambda self, key: False

        reader = MagicMock()
        reader.is_encrypted = False
        reader.metadata = {}
        reader.pages = [rotated_page]
        mock_pdf_reader.return_value = reader
        mock_pdf_writer.return_value = mock_writer

        pdf_path = tmp_path / "rotated.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 rotated")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is not None
        rotated_page.rotate.assert_called_once_with(-90)

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfWriter")
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_watermark_level0_no_action(self, mock_pdf_reader, mock_pdf_writer, mock_reader, mock_writer, cleaner_config, tmp_path):
        """Watermark level 0 does not modify page contents."""
        from smartlit.pdf_cleaner import PDFCleaner

        mock_pdf_reader.return_value = mock_reader
        mock_pdf_writer.return_value = mock_writer

        # Set watermark level to 0
        cleaner_config.watermark_level = 0
        page = mock_reader.pages[0]

        pdf_path = tmp_path / "nowm.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 nowm")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is not None
        # Page should not have been inspected for watermark content
        # (no get_data or content stream access)
        assert not hasattr(page, "get_data") or not page.get_data.called

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfWriter")
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_metadata_removal(self, mock_pdf_reader, mock_pdf_writer, mock_reader, mock_writer, cleaner_config, tmp_path):
        """Metadata is stripped when remove_metadata is True."""
        from smartlit.pdf_cleaner import PDFCleaner

        mock_pdf_reader.return_value = mock_reader
        mock_pdf_writer.return_value = mock_writer
        cleaner_config.remove_metadata = True

        pdf_path = tmp_path / "meta.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 meta")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is not None
        # Verify add_metadata was called with empty strings
        mock_writer.add_metadata.assert_called_once()
        metadata_args = mock_writer.add_metadata.call_args[0][0]
        assert metadata_args["/Author"] == ""
        assert metadata_args["/Creator"] == ""

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfWriter")
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_metadata_preserved_when_disabled(self, mock_pdf_reader, mock_pdf_writer, mock_reader, mock_writer, cleaner_config, tmp_path):
        """Metadata is preserved when remove_metadata is False."""
        from smartlit.pdf_cleaner import PDFCleaner

        mock_pdf_reader.return_value = mock_reader
        mock_pdf_writer.return_value = mock_writer
        cleaner_config.remove_metadata = False

        pdf_path = tmp_path / "meta.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 meta")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is not None
        # Should preserve original metadata, not blank it
        mock_writer.add_metadata.assert_called_once()
        metadata_args = mock_writer.add_metadata.call_args[0][0]
        assert metadata_args["/Author"] == "Test Author"

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_corrupted_pdf_returns_none(self, mock_pdf_reader, cleaner_config, tmp_path):
        """Corrupted PDF returns None."""
        from smartlit.pdf_cleaner import PDFCleaner
        from pypdf.errors import PdfReadError

        mock_pdf_reader.side_effect = PdfReadError("Bad PDF")
        cleaner_config.remove_metadata = True

        pdf_path = tmp_path / "corrupted.pdf"
        pdf_path.write_bytes(b"not a pdf")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is None

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfWriter")
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_output_file_created(self, mock_pdf_reader, mock_pdf_writer, mock_reader, mock_writer, cleaner_config, tmp_path):
        """Output file is created in the configured output directory."""
        from smartlit.pdf_cleaner import PDFCleaner

        mock_pdf_reader.return_value = mock_reader
        mock_pdf_writer.return_value = mock_writer

        pdf_path = tmp_path / "output_test.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 output")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is not None
        assert result.parent.exists()
        assert result.name == "output_test.pdf"
        mock_writer.write.assert_called_once()

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", False)
    def test_pypdf_not_installed(self, cleaner_config, tmp_path):
        """Returns None when pypdf is not installed."""
        from smartlit.pdf_cleaner import PDFCleaner

        pdf_path = tmp_path / "test.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is None

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    def test_nonexistent_file(self, cleaner_config, tmp_path):
        """Returns None when PDF file does not exist."""
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(tmp_path / "nonexistent.pdf")

        assert result is None

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfWriter")
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_watermark_level1_detection(self, mock_pdf_reader, mock_pdf_writer, mock_writer, cleaner_config, tmp_path):
        """Watermark level 1 detects known watermark patterns."""
        from smartlit.pdf_cleaner import PDFCleaner

        # Create a page with watermark content stream
        wm_page = MagicMock()
        wm_page.get.return_value = 0  # No rotation

        # Mock content stream with watermark text
        content_data = b"BT /F1 12 Tf (This is a DRAFT document) Tj ET"
        content_stream = MagicMock()
        content_stream.get_data.return_value = content_data

        wm_page.__contains__ = lambda self, key: key == "/Contents"
        wm_page.__getitem__ = lambda self, key: content_stream if key == "/Contents" else MagicMock()
        wm_page.get.side_effect = lambda key, default=0: 0 if key == "/Rotate" else default

        reader = MagicMock()
        reader.is_encrypted = False
        reader.metadata = {}
        reader.pages = [wm_page]
        mock_pdf_reader.return_value = reader
        mock_pdf_writer.return_value = mock_writer

        pdf_path = tmp_path / "wm.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 wm")

        cleaner_config.watermark_level = 1
        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is not None

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.PdfWriter")
    @patch("smartlit.pdf_cleaner.PdfReader")
    def test_clean_exception_returns_none(self, mock_pdf_reader, mock_pdf_writer, mock_reader, mock_writer, cleaner_config, tmp_path):
        """Unexpected exceptions during clean return None."""
        from smartlit.pdf_cleaner import PDFCleaner

        mock_pdf_reader.return_value = mock_reader
        mock_writer.write.side_effect = IOError("Disk full")
        mock_pdf_writer.return_value = mock_writer

        pdf_path = tmp_path / "error.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 error")

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.clean(pdf_path)

        assert result is None
