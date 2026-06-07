"""Tests for smartlit.image_converter (Phase 2.2 T2.3)."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from smartlit.image_converter import ImageConverter, ImageConverterConfig


class TestImageConverterConfig:
    def test_defaults(self):
        cfg = ImageConverterConfig()
        assert cfg.enabled is True
        assert cfg.ocr_enabled is True
        assert cfg.ocr_language == "chi_sim+eng"
        assert ".jpg" in cfg.supported_formats
        assert ".png" in cfg.supported_formats
        assert ".tiff" in cfg.supported_formats

    def test_custom_config(self):
        cfg = ImageConverterConfig(
            enabled=False, ocr_enabled=False, ocr_language="eng",
            supported_formats=[".jpg"],
        )
        assert cfg.enabled is False
        assert cfg.ocr_enabled is False
        assert cfg.supported_formats == [".jpg"]


class TestImageConverter:
    def test_can_convert(self):
        conv = ImageConverter()
        assert conv.can_convert(".jpg")
        assert conv.can_convert(".jpeg")
        assert conv.can_convert(".png")
        assert conv.can_convert(".tiff")
        assert conv.can_convert(".tif")
        assert conv.can_convert(".bmp")
        assert conv.can_convert(".JPG")  # case insensitive
        assert not conv.can_convert(".pdf")
        assert not conv.can_convert(".docx")

    def test_custom_formats(self):
        cfg = ImageConverterConfig(supported_formats=[".jpg"])
        conv = ImageConverter(config=cfg)
        assert conv.can_convert(".jpg")
        assert not conv.can_convert(".png")

    def test_disabled(self, tmp_path):
        cfg = ImageConverterConfig(enabled=False)
        conv = ImageConverter(config=cfg)
        # Create a dummy image file
        img = tmp_path / "test.jpg"
        img.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100)
        result = conv.convert(img)
        assert result is None

    def test_unsupported_format(self, tmp_path):
        conv = ImageConverter()
        f = tmp_path / "test.xyz"
        f.write_bytes(b"data")
        result = conv.convert(f)
        assert result is None

    def test_nonexistent_file(self):
        conv = ImageConverter()
        result = conv.convert(Path("nonexistent.jpg"))
        assert result is None

    @patch("smartlit.image_converter.img2pdf")
    def test_convert_success(self, mock_img2pdf, tmp_path):
        mock_img2pdf.convert.return_value = b"%PDF-1.4 fake pdf content"
        cfg = ImageConverterConfig(ocr_enabled=False)
        conv = ImageConverter(config=cfg)

        img = tmp_path / "test.jpg"
        img.write_bytes(b"\xff\xd8\xff" + b"\x00" * 50)

        result = conv.convert(img)
        assert result is not None
        assert result.suffix == ".pdf"
        assert result.stem == "test"
        mock_img2pdf.convert.assert_called_once_with(str(img))

    @patch("smartlit.image_converter.img2pdf")
    def test_convert_img2pdf_failure(self, mock_img2pdf, tmp_path):
        mock_img2pdf.convert.side_effect = Exception("conversion failed")
        cfg = ImageConverterConfig(ocr_enabled=False)
        conv = ImageConverter(config=cfg)

        img = tmp_path / "test.png"
        img.write_bytes(b"\x89PNG" + b"\x00" * 50)

        result = conv.convert(img)
        assert result is None

    @patch("smartlit.image_converter.ocrmypdf")
    @patch("smartlit.image_converter.img2pdf")
    @patch("smartlit.image_converter.HAS_OCRMYPDF", True)
    @patch("smartlit.image_converter.HAS_IMG2PDF", True)
    def test_convert_with_ocr(self, mock_img2pdf, mock_ocr, tmp_path):
        mock_img2pdf.convert.return_value = b"%PDF-1.4 fake"
        cfg = ImageConverterConfig(ocr_enabled=True, ocr_language="eng")
        conv = ImageConverter(config=cfg)

        img = tmp_path / "test.jpg"
        img.write_bytes(b"\xff\xd8\xff" + b"\x00" * 50)

        result = conv.convert(img)
        assert result is not None
        mock_ocr.ocr.assert_called_once()

    @patch("smartlit.image_converter.img2pdf")
    @patch("smartlit.image_converter.HAS_IMG2PDF", True)
    def test_convert_no_img2pdf(self, mock_img2pdf, tmp_path):
        # Simulate img2pdf not available
        with patch("smartlit.image_converter.HAS_IMG2PDF", False):
            conv = ImageConverter()
            img = tmp_path / "test.jpg"
            img.write_bytes(b"\xff\xd8\xff" + b"\x00" * 50)
            result = conv.convert(img)
            assert result is None

    @patch("smartlit.image_converter.ocrmypdf")
    @patch("smartlit.image_converter.img2pdf")
    @patch("smartlit.image_converter.HAS_OCRMYPDF", True)
    @patch("smartlit.image_converter.HAS_IMG2PDF", True)
    def test_ocr_failure_graceful(self, mock_img2pdf, mock_ocr, tmp_path):
        mock_img2pdf.convert.return_value = b"%PDF-1.4 fake"
        mock_ocr.ocr.side_effect = Exception("tesseract not found")
        cfg = ImageConverterConfig(ocr_enabled=True)
        conv = ImageConverter(config=cfg)

        img = tmp_path / "test.jpg"
        img.write_bytes(b"\xff\xd8\xff" + b"\x00" * 50)

        result = conv.convert(img)
        # Should still return the PDF even if OCR fails
        assert result is not None
