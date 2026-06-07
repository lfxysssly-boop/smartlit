"""Image-to-PDF converter for SmartLit (Phase 2.2 T2.3).

Converts image files (JPG, PNG, TIFF, BMP) to PDF using img2pdf (lossless),
with optional OCR text layer via OCRmyPDF + Tesseract.
"""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, Field

from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.image_converter")

# Optional imports with guard pattern
try:
    import img2pdf
    HAS_IMG2PDF = True
except ImportError:
    img2pdf = None  # type: ignore[assignment]
    HAS_IMG2PDF = False

try:
    import ocrmypdf
    HAS_OCRMYPDF = True
except ImportError:
    ocrmypdf = None  # type: ignore[assignment]
    HAS_OCRMYPDF = False


class ImageConverterConfig(BaseModel):
    """Configuration for image-to-PDF conversion."""
    enabled: bool = True
    ocr_enabled: bool = True
    ocr_language: str = "chi_sim+eng"
    supported_formats: list[str] = Field(
        default_factory=lambda: [".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp"]
    )


class ImageConverter:
    """Convert image files to PDF with optional OCR."""

    def __init__(self, config: ImageConverterConfig | None = None) -> None:
        self.config = config or ImageConverterConfig()
        self._formats: set[str] = set(f.lower() for f in self.config.supported_formats)

    def can_convert(self, ext: str) -> bool:
        """Return True if the given extension is a supported image format."""
        return ext.lower() in self._formats

    def convert(self, image_path: Path, output_dir: Path | None = None) -> Path | None:
        """Convert an image to PDF and return the output path, or None on failure.

        Steps:
        1. Validate format
        2. img2pdf lossless embed
        3. OCRmyPDF add text layer (if available and enabled)
        """
        image_path = Path(image_path)
        ext = image_path.suffix.lower()

        if not self.config.enabled:
            logger.info("Image conversion is disabled")
            return None

        if not self.can_convert(ext):
            logger.warning("Unsupported image format: %s", ext)
            return None

        if not image_path.exists():
            logger.error("Image file not found: %s", image_path)
            return None

        if not HAS_IMG2PDF:
            logger.error("img2pdf not installed, cannot convert images to PDF")
            return None

        out_dir = output_dir or image_path.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        output_path = out_dir / f"{image_path.stem}.pdf"

        # Step 1: Lossless image-to-PDF
        try:
            pdf_bytes = img2pdf.convert(str(image_path))
            output_path.write_bytes(pdf_bytes)
            logger.info("Image converted to PDF: %s -> %s", image_path, output_path)
        except Exception:
            logger.exception("img2pdf conversion failed for %s", image_path)
            return None

        # Step 2: OCR text layer (optional)
        if self.config.ocr_enabled and HAS_OCRMYPDF:
            try:
                ocrmypdf.ocr(
                    str(output_path),
                    str(output_path),
                    language=self.config.ocr_language,
                    force_ocr=True,
                    skip_text=True,
                )
                logger.info("OCR text layer added: %s", output_path)
            except Exception:
                logger.warning("OCR failed for %s, PDF without text layer", output_path)
        elif self.config.ocr_enabled and not HAS_OCRMYPDF:
            logger.info("OCRmyPDF not available, skipping OCR for %s", image_path)

        return output_path
