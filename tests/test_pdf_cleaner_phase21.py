"""Tests for Phase 2.1 PDF cleaner enhancements (T1.2 + T1.3)."""

from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from smartlit.config import CleanerConfig


@pytest.fixture
def cleaner_config(tmp_path):
    return CleanerConfig(
        enabled=True,
        watermark_level=0,
        remove_metadata=True,
        output_dir=str(tmp_path / "cleaned"),
        rotation_correction=True,
        border_cropping=True,
        blank_page_removal=True,
        blank_page_image_threshold=0.03,
        border_crop_margin=0.05,
        border_dark_threshold=0.90,
    )


@pytest.fixture
def cleaner_config_no_crop(tmp_path):
    return CleanerConfig(
        enabled=True,
        output_dir=str(tmp_path / "cleaned"),
        border_cropping=False,
        blank_page_removal=False,
    )


class TestPasswordDictionary:
    """Test T1.3 password dictionary functionality."""

    def test_builtin_passwords_not_empty(self):
        from smartlit.pdf_cleaner import BUILTIN_PASSWORDS
        assert len(BUILTIN_PASSWORDS) > 0
        assert "" in BUILTIN_PASSWORDS
        assert "cnki" in BUILTIN_PASSWORDS
        assert "123456" in BUILTIN_PASSWORDS

    def test_builtin_passwords_include_years(self):
        from smartlit.pdf_cleaner import BUILTIN_PASSWORDS
        for year in range(2016, 2027):
            assert str(year) in BUILTIN_PASSWORDS

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    @patch("smartlit.pdf_cleaner.HAS_PIKEPDF", False)
    @patch("smartlit.pdf_cleaner.HAS_FITZ", False)
    def test_is_encrypted_with_pypdf(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)

        with patch("smartlit.pdf_cleaner.PdfReader") as mock_reader:
            mock_reader.return_value.is_encrypted = True
            result = cleaner._is_encrypted(tmp_path / "test.pdf")
            assert result is True

    @patch("smartlit.pdf_cleaner.HAS_PIKEPDF", True)
    def test_try_pikepdf_decrypt_success(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)
        pdf_path = tmp_path / "encrypted.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")

        mock_pdf = MagicMock()
        mock_pdf.is_encrypted = True

        # Create a proper context manager mock
        mock_ctx = MagicMock()
        mock_ctx.__enter__ = MagicMock(return_value=mock_pdf)
        mock_ctx.__exit__ = MagicMock(return_value=False)

        with patch("smartlit.pdf_cleaner.pikepdf") as mock_pikepdf:
            mock_pikepdf.open.return_value = mock_ctx
            mock_pikepdf.PasswordError = type("PasswordError", (Exception,), {})
            mock_pikepdf._core = MagicMock()

            result = cleaner._try_pikepdf_decrypt(pdf_path, ["", "123456"])
            # Should attempt opening with each password
            assert mock_pikepdf.open.call_count >= 1

    @patch("smartlit.pdf_cleaner.HAS_PYPDF", True)
    def test_try_pypdf_decrypt_success(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)
        pdf_path = tmp_path / "encrypted.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")

        with patch("smartlit.pdf_cleaner.PdfReader") as mock_reader_cls:
            mock_reader = MagicMock()
            mock_reader.is_encrypted = True
            mock_reader.decrypt.return_value = 1
            mock_reader.pages = []
            mock_reader_cls.return_value = mock_reader

            with patch("smartlit.pdf_cleaner.PdfWriter") as mock_writer_cls:
                mock_writer = MagicMock()
                mock_writer_cls.return_value = mock_writer

                result = cleaner._try_pypdf_decrypt(pdf_path, ["", "test"])
                assert result is not None

    def test_load_custom_passwords(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)

        dict_file = tmp_path / "passwords.txt"
        dict_file.write_text("pass1\npass2\n\npass3\n", encoding="utf-8")

        passwords = cleaner._load_custom_passwords(dict_file)
        assert passwords == ["pass1", "pass2", "pass3"]

    def test_load_custom_passwords_missing_file(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)
        passwords = cleaner._load_custom_passwords(tmp_path / "nonexistent.txt")
        assert passwords == []


class TestBorderCropping:
    """Test T1.2 border cropping functionality."""

    @patch("smartlit.pdf_cleaner.HAS_FITZ", False)
    def test_crop_no_fitz(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.crop_dark_borders(tmp_path / "test.pdf")
        assert result is None

    @patch("smartlit.pdf_cleaner.HAS_FITZ", True)
    def test_crop_disabled(self, cleaner_config_no_crop, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config_no_crop)
        result = cleaner.crop_dark_borders(tmp_path / "test.pdf")
        assert result is None

    @patch("smartlit.pdf_cleaner.HAS_FITZ", True)
    def test_crop_no_dark_borders(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        pdf_path = tmp_path / "clean.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")

        cleaner = PDFCleaner(config=cleaner_config)

        # Mock fitz document with no dark borders
        mock_page = MagicMock()
        mock_page.rotation = 0
        mock_page.rect = MagicMock(x0=0, y0=0, x1=595, y1=842)

        # Mock pixmap with all white pixels
        mock_pix = MagicMock()
        mock_pix.width = 100
        mock_pix.height = 100
        mock_pix.n = 3
        mock_pix.samples = bytes([255] * 100 * 100 * 3)
        mock_page.get_pixmap.return_value = mock_pix

        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=1)
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)

        with patch("smartlit.pdf_cleaner.fitz") as mock_fitz:
            mock_fitz.open.return_value = mock_doc
            result = cleaner.crop_dark_borders(pdf_path)

        # No dark borders means no output
        assert result is None

    @patch("smartlit.pdf_cleaner.HAS_FITZ", True)
    @patch("smartlit.pdf_cleaner.HAS_NUMPY", False)
    def test_crop_without_numpy_fallback(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        pdf_path = tmp_path / "test.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")

        cleaner = PDFCleaner(config=cleaner_config)

        mock_page = MagicMock()
        mock_page.rotation = 0

        mock_pix = MagicMock()
        mock_pix.width = 50
        mock_pix.height = 50
        mock_pix.n = 3
        mock_pix.pixel.return_value = (255, 255, 255)
        mock_page.get_pixmap.return_value = mock_pix

        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=1)
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)

        with patch("smartlit.pdf_cleaner.fitz") as mock_fitz:
            mock_fitz.open.return_value = mock_doc
            result = cleaner.crop_dark_borders(pdf_path)

        # Fallback mode logs but doesn't crop
        assert result is None


class TestBlankPageRemoval:
    """Test T1.2 blank page removal functionality."""

    @patch("smartlit.pdf_cleaner.HAS_FITZ", False)
    def test_remove_blank_no_fitz(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)
        result = cleaner.remove_blank_pages(tmp_path / "test.pdf")
        assert result is None

    @patch("smartlit.pdf_cleaner.HAS_FITZ", True)
    def test_remove_blank_disabled(self, cleaner_config_no_crop, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config_no_crop)
        result = cleaner.remove_blank_pages(tmp_path / "test.pdf")
        assert result is None

    @patch("smartlit.pdf_cleaner.HAS_FITZ", True)
    @patch("smartlit.pdf_cleaner.HAS_NUMPY", False)
    def test_is_blank_page_text_only(self, cleaner_config):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)

        # Page with no text and no image content
        blank_page = MagicMock()
        blank_page.get_text.return_value = ""
        blank_page.get_pixmap.return_value = MagicMock(width=10, height=10, n=3, pixel=MagicMock(return_value=(255, 255, 255)))

        assert cleaner._is_blank_page(blank_page, 10, 0.03) is True

        # Page with text
        text_page = MagicMock()
        text_page.get_text.return_value = "This page has enough text to not be blank."

        assert cleaner._is_blank_page(text_page, 10, 0.03) is False


class TestRotationDetection:
    """Test T1.2 rotation detection enhancement."""

    @patch("smartlit.pdf_cleaner.HAS_FITZ", False)
    def test_detect_rotation_no_fitz(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        cleaner = PDFCleaner(config=cleaner_config)
        warnings = cleaner.detect_rotation_issues(tmp_path / "test.pdf")
        assert warnings == []

    @patch("smartlit.pdf_cleaner.HAS_FITZ", True)
    def test_detect_rotation_normal_page(self, cleaner_config, tmp_path):
        from smartlit.pdf_cleaner import PDFCleaner

        pdf_path = tmp_path / "normal.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")

        cleaner = PDFCleaner(config=cleaner_config)

        mock_page = MagicMock()
        mock_page.rotation = 0
        mock_page.rect = MagicMock(width=595, height=842)
        mock_page.get_text.return_value = "Normal text content"
        mock_page.get_text_dict.return_value = {
            "blocks": [
                {"type": 0, "bbox": [50, 50, 500, 200], "lines": [{"spans": []}]},
                {"type": 0, "bbox": [50, 300, 500, 600], "lines": [{"spans": []}]},
            ]
        }

        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=1)
        mock_doc.__getitem__ = MagicMock(return_value=mock_page)

        with patch("smartlit.pdf_cleaner.fitz") as mock_fitz:
            mock_fitz.open.return_value = mock_doc
            warnings = cleaner.detect_rotation_issues(pdf_path)

        # Normal distribution should not warn
        assert len(warnings) == 0
