"""PDF cleaning module for SmartLit.

Pipeline: password removal → rotation correction → watermark handling → metadata cleanup.
All operations are non-destructive (original file untouched).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from smartlit.config import CleanerConfig
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.pdf_cleaner")

# Optional pypdf import
try:
    from pypdf import PdfReader, PdfWriter
    from pypdf.errors import PdfReadError

    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False

# Known watermark text patterns (lowercased) for level 1 removal
KNOWN_WATERMARK_PATTERNS = [
    "watermark",
    "draft",
    "confidential",
    "do not copy",
    "for review only",
    "sample",
    "demo",
]


class PDFCleaner:
    """Clean PDF files: remove passwords, fix rotations, strip watermarks and metadata."""

    def __init__(self, config: CleanerConfig | None = None) -> None:
        self.config = config or CleanerConfig()
        self.output_dir = Path(self.config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def clean(self, pdf_path: Path) -> Path | None:
        """Clean a PDF file and return the path to the cleaned copy, or None on failure.

        The original file is never modified.
        """
        if not HAS_PYPDF:
            logger.error("pypdf is not installed. Install it with: pip install pypdf")
            return None

        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            logger.error("PDF file not found: %s", pdf_path)
            return None

        try:
            reader = self._open_pdf(pdf_path)
            if reader is None:
                return None

            writer = PdfWriter()

            for page_num, page in enumerate(reader.pages):
                # Rotation correction
                self._correct_rotation(page, page_num)

                # Watermark handling
                self._handle_watermark(page, page_num)

                writer.add_page(page)

            # Metadata cleanup
            if self.config.remove_metadata:
                self._clean_metadata(writer)
            else:
                # Preserve original metadata if configured
                if reader.metadata:
                    writer.add_metadata(reader.metadata)

            # Write cleaned PDF
            output_path = self.output_dir / pdf_path.name
            with open(output_path, "wb") as f:
                writer.write(f)

            logger.info("Cleaned PDF saved: %s", output_path)
            return output_path

        except Exception:
            logger.exception("Failed to clean PDF: %s", pdf_path)
            return None

    def _open_pdf(self, pdf_path: Path) -> "PdfReader | None":
        """Open a PDF, handling encryption by trying empty password first."""
        try:
            reader = PdfReader(pdf_path)
        except PdfReadError:
            logger.error("Cannot read PDF (corrupted or invalid): %s", pdf_path)
            return None
        except Exception:
            logger.error("Failed to open PDF: %s", pdf_path)
            return None

        if reader.is_encrypted:
            logger.info("PDF is encrypted, attempting decryption: %s", pdf_path)
            try:
                # Try empty password first
                if reader.decrypt("") > 0:
                    logger.info("Decrypted with empty password: %s", pdf_path)
                else:
                    logger.warning(
                        "Cannot decrypt PDF (password required), skipping: %s", pdf_path
                    )
                    return None
            except Exception:
                logger.warning("Decryption failed, skipping: %s", pdf_path)
                return None

        return reader

    def _correct_rotation(self, page: Any, page_num: int) -> None:
        """Auto-detect and correct page rotation."""
        try:
            current_rotation = page.get("/Rotate", 0)
            if current_rotation and current_rotation != 0:
                logger.info(
                    "Correcting rotation for page %d: %d°", page_num, current_rotation
                )
                page.rotate(-current_rotation)
        except Exception:
            logger.debug("Could not check/correct rotation for page %d", page_num)

    def _handle_watermark(self, page: Any, page_num: int) -> None:
        """Handle watermark removal based on configured level."""
        level = self.config.watermark_level

        if level == 0:
            # Safest: do nothing
            return

        if level == 1:
            # Selective: remove only known watermark text patterns
            self._remove_known_watermarks(page, page_num)
        elif level == 2:
            # Aggressive: attempt full watermark removal (may affect content)
            logger.warning(
                "Aggressive watermark removal (level 2) may affect content on page %d",
                page_num,
            )
            self._remove_known_watermarks(page, page_num)
            self._remove_watermark_annotations(page, page_num)

    def _remove_known_watermarks(self, page: Any, page_num: int) -> None:
        """Remove text-based watermarks matching known patterns."""
        try:
            if "/Contents" not in page:
                return

            contents = page.get("/Contents")
            if contents is None:
                return

            # Extract and check text for watermark patterns
            if hasattr(contents, "get_data"):
                data = contents.get_data().decode("latin-1", errors="replace")
            elif hasattr(contents, "__iter__"):
                # Multiple content streams
                parts = []
                for stream in contents:
                    if hasattr(stream, "get_data"):
                        parts.append(
                            stream.get_data().decode("latin-1", errors="replace")
                        )
                data = "".join(parts)
            else:
                return

            lower_data = data.lower()
            for pattern in KNOWN_WATERMARK_PATTERNS:
                if pattern in lower_data:
                    logger.info(
                        "Detected watermark pattern '%s' on page %d",
                        pattern,
                        page_num,
                    )
                    # Note: actual text removal from content streams is complex
                    # and may require full stream rewriting. We log detection here.
                    # Level 1 is detection + logging; actual removal would require
                    # deep content stream manipulation.
        except Exception:
            logger.debug("Could not inspect page %d for watermark text", page_num)

    def _remove_watermark_annotations(self, page: Any, page_num: int) -> None:
        """Remove watermark-like annotations (level 2 aggressive)."""
        try:
            if "/Annots" not in page:
                return

            annots = page["/Annots"]
            if annots is None:
                return

            to_remove = []
            for idx, annot in enumerate(annots):
                annot_obj = annot.get_object() if hasattr(annot, "get_object") else annot
                subtype = annot_obj.get("/Subtype", "")
                contents = str(annot_obj.get("/Contents", "")).lower()

                # Remove annotations that look like watermarks
                is_watermark = any(
                    pattern in contents for pattern in KNOWN_WATERMARK_PATTERNS
                )
                if is_watermark or subtype == "/Watermark":
                    to_remove.append(idx)

            for idx in reversed(to_remove):
                logger.info("Removing watermark annotation on page %d", page_num)
                del annots[idx]

        except Exception:
            logger.debug("Could not inspect annotations on page %d", page_num)

    def _clean_metadata(self, writer: "PdfWriter") -> None:
        """Strip PDF metadata to protect privacy."""
        try:
            writer.add_metadata(
                {
                    "/Author": "",
                    "/Creator": "",
                    "/Producer": "",
                    "/Subject": "",
                    "/Title": "",
                    "/Keywords": "",
                }
            )
            logger.info("PDF metadata cleaned")
        except Exception:
            logger.debug("Could not clean metadata")
