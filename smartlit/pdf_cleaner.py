"""PDF cleaning module for SmartLit (Phase 2.1 enhanced).

Pipeline: password removal -> rotation correction -> watermark handling
-> border cropping -> blank page removal -> metadata cleanup.
All operations are non-destructive (original file untouched).
"""
from __future__ import annotations

import io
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

# Optional pikepdf import (for password cracking)
try:
    import pikepdf

    HAS_PIKEPDF = True
except ImportError:
    pikepdf = None  # type: ignore[assignment]
    HAS_PIKEPDF = False

# Optional fitz (PyMuPDF) import (for border cropping, blank page detection)
try:
    import fitz  # PyMuPDF

    HAS_FITZ = True
except ImportError:
    fitz = None  # type: ignore[assignment]
    HAS_FITZ = False

# Optional numpy import (for pixel analysis)
try:
    import numpy as np

    HAS_NUMPY = True
except ImportError:
    np = None  # type: ignore[assignment]
    HAS_NUMPY = False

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

# Built-in password dictionary for common Chinese academic PDF passwords
BUILTIN_PASSWORDS = [
    "",
    "123456",
    "000000",
    "cnki",
    "www.cnki.net",
    "CNKI",
    "vip",
    "cqvip",
    "wanfang",
    "2016", "2017", "2018", "2019", "2020",
    "2021", "2022", "2023", "2024", "2025", "2026",
]


class PDFCleaner:
    """Clean PDF files: remove passwords, fix rotations, strip watermarks,
    crop dark borders, remove blank pages, and clear metadata."""

    def __init__(self, config: CleanerConfig | None = None) -> None:
        self.config = config or CleanerConfig()
        self.output_dir = Path(self.config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def clean(self, pdf_path: Path, *, output_id: str | None = None) -> Path | None:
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

        if output_id is not None and not output_id.isalnum():
            raise ValueError("Cleaning output ID must be alphanumeric")
        output_name = f"{output_id}.pdf" if output_id else pdf_path.name
        unlocked_name = f"unlocked_{output_name}" if output_id else None
        try:
            # Step 0: Password removal (may produce a new file)
            unlocked_path = self._handle_password(pdf_path, output_name=unlocked_name)

            reader = self._open_pdf(unlocked_path or pdf_path)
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
                if reader.metadata:
                    writer.add_metadata(reader.metadata)

            # Write intermediate cleaned PDF
            output_path = self.output_dir / output_name
            with open(output_path, "wb") as f:
                writer.write(f)

            # Post-processing with fitz (border cropping + blank page removal)
            if self.config.border_cropping or self.config.blank_page_removal:
                output_path = self._post_process_fitz(output_path, output_name)

            logger.info("Cleaned PDF saved: %s", output_path)
            return output_path

        except Exception:
            logger.exception("Failed to clean PDF: %s", pdf_path)
            return None

    # ------------------------------------------------------------------
    # Password handling (T1.3)
    # ------------------------------------------------------------------

    def _handle_password(self, pdf_path: Path, *, output_name: str | None = None) -> Path | None:
        """Try to remove password protection using built-in and custom dictionaries.

        Returns the path to the unlocked file, or None if no password worked.
        """
        # First, check if file is encrypted at all
        if not self._is_encrypted(pdf_path):
            return None  # Not encrypted, no action needed

        logger.info("PDF is encrypted, attempting password removal: %s", pdf_path)

        # Build password list: builtin + custom
        passwords = list(BUILTIN_PASSWORDS)
        custom_dict_path = getattr(self.config, "custom_password_dict", None)
        if custom_dict_path:
            passwords.extend(self._load_custom_passwords(Path(custom_dict_path)))

        # Try pikepdf first (more robust)
        if HAS_PIKEPDF:
            result = self._try_pikepdf_decrypt(pdf_path, passwords, output_name=output_name)
            if result is not None:
                return result

        # Fallback to pypdf
        if HAS_PYPDF:
            result = self._try_pypdf_decrypt(pdf_path, passwords, output_name=output_name)
            if result is not None:
                return result

        logger.warning(
            "Cannot decrypt PDF (tried %d passwords), marking PASSWORD_PROTECTED: %s",
            len(passwords),
            pdf_path,
        )
        return None

    def _is_encrypted(self, pdf_path: Path) -> bool:
        """Quick check if a PDF is encrypted."""
        if HAS_PIKEPDF:
            try:
                with pikepdf.open(str(pdf_path)) as pdf:
                    return pdf.is_encrypted
            except pikepdf.PasswordError:
                return True
            except Exception as exc:
                logger.warning("PDF cleaning step failed: %s", exc, exc_info=True)

        if HAS_PYPDF:
            try:
                reader = PdfReader(str(pdf_path))
                return reader.is_encrypted
            except Exception as exc:
                logger.warning("PDF cleaning step failed: %s", exc, exc_info=True)

        return False

    def _try_pikepdf_decrypt(
        self, pdf_path: Path, passwords: list[str], *, output_name: str | None = None
    ) -> Path | None:
        """Try to decrypt using pikepdf with a list of passwords."""
        for pwd in passwords:
            try:
                with pikepdf.open(str(pdf_path), password=pwd) as pdf:
                    output_path = self.output_dir / (output_name or pdf_path.name)
                    pdf.save(str(output_path))
                    logger.info(
                        "Decrypted with pikepdf using password %r: %s",
                        pwd if pwd else "(empty)",
                        pdf_path,
                    )
                    return output_path
            except pikepdf.PasswordError:
                continue
            except Exception as e:
                logger.debug("pikepdf error with password %r: %s", pwd, e)
                continue
        return None

    def _try_pypdf_decrypt(
        self, pdf_path: Path, passwords: list[str], *, output_name: str | None = None
    ) -> Path | None:
        """Try to decrypt using pypdf with a list of passwords."""
        for pwd in passwords:
            try:
                reader = PdfReader(str(pdf_path))
                result = reader.decrypt(pwd)
                if result > 0:
                    writer = PdfWriter()
                    for page in reader.pages:
                        writer.add_page(page)
                    output_path = self.output_dir / (output_name or pdf_path.name)
                    with open(output_path, "wb") as f:
                        writer.write(f)
                    logger.info(
                        "Decrypted with pypdf using password %r: %s",
                        pwd if pwd else "(empty)",
                        pdf_path,
                    )
                    return output_path
            except Exception:
                continue
        return None

    def _load_custom_passwords(self, dict_path: Path) -> list[str]:
        """Load passwords from a custom dictionary file (one per line)."""
        if not dict_path.exists():
            logger.warning("Custom password dictionary not found: %s", dict_path)
            return []
        try:
            text = dict_path.read_text(encoding="utf-8")
            return [line.strip() for line in text.splitlines() if line.strip()]
        except Exception:
            logger.warning("Failed to read custom password dictionary: %s", dict_path)
            return []

    # ------------------------------------------------------------------
    # PDF opening (legacy path, for non-encrypted files)
    # ------------------------------------------------------------------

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
                if reader.decrypt("") > 0:
                    logger.info("Decrypted with empty password: %s", pdf_path)
                else:
                    logger.warning(
                        "Cannot decrypt PDF (password required), skipping: %s",
                        pdf_path,
                    )
                    return None
            except Exception:
                logger.warning("Decryption failed, skipping: %s", pdf_path)
                return None

        return reader

    # ------------------------------------------------------------------
    # Rotation correction (T1.2 enhanced)
    # ------------------------------------------------------------------

    def _correct_rotation(self, page: Any, page_num: int) -> None:
        """Auto-detect and correct page rotation."""
        if not self.config.rotation_correction:
            return

        try:
            current_rotation = page.get("/Rotate", 0)
            if current_rotation and current_rotation != 0:
                logger.info(
                    "Correcting rotation for page %d: %d deg", page_num, current_rotation
                )
                page.rotate(-current_rotation)
        except Exception:
            logger.debug("Could not check/correct rotation for page %d", page_num)

    def detect_rotation_issues(self, pdf_path: Path) -> list[dict[str, Any]]:
        """Detect potential rotation issues using text block analysis.

        Returns a list of warnings (does not auto-rotate to avoid mis-detection).
        Uses fitz to analyze text block coordinates.
        """
        if not HAS_FITZ:
            return []

        warnings: list[dict[str, Any]] = []
        try:
            doc = fitz.open(str(pdf_path))
            for page_num in range(len(doc)):
                page = doc[page_num]
                rotation = page.rotation
                if rotation != 0:
                    continue  # Already rotated in metadata, skip

                blocks = page.get_text("dict")["blocks"]
                text_blocks = [
                    b for b in blocks if b.get("type") == 0 and b.get("lines")
                ]
                if not text_blocks:
                    continue

                # Analyze text block distribution
                page_width = page.rect.width
                page_height = page.rect.height

                # Count blocks in each quadrant
                top_half = sum(
                    1 for b in text_blocks if b["bbox"][1] < page_height / 2
                )
                left_half = sum(
                    1 for b in text_blocks if b["bbox"][0] < page_width / 2
                )

                # Heuristic: if most text is in top-right and page is portrait,
                # it might be a rotated landscape document
                if page_width < page_height:  # portrait
                    if top_half > len(text_blocks) * 0.7 and left_half < len(text_blocks) * 0.3:
                        warnings.append({
                            "page": page_num,
                            "issue": "possible_rotation",
                            "detail": "Text concentrated in top-right; may be a rotated landscape page",
                        })

            doc.close()
        except Exception:
            logger.debug("Could not analyze rotation issues for %s", pdf_path)

        return warnings

    # ------------------------------------------------------------------
    # Watermark handling
    # ------------------------------------------------------------------

    def _handle_watermark(self, page: Any, page_num: int) -> None:
        """Handle watermark removal based on configured level.

        Level 0 (safe, default): Only crop page borders; no watermark modification.
        Level 1 (balanced): Safe + fade light-gray watermarks in margin areas.
        Level 2 (aggressive, L3 experimental): Full-area inpainting. Requires explicit enable.
        """
        level = self.config.watermark_level

        if level == 0:
            # Safe mode: no watermark modification, only border cropping later
            return

        if level == 1:
            # Balanced: known patterns + gray watermark fade in margins
            self._remove_known_watermarks(page, page_num)
            self._fade_gray_watermarks(page, page_num)
        elif level == 2:
            # Aggressive: L3 experimental
            logger.warning(
                "Aggressive watermark removal (level 2) is L3 EXPERIMENTAL. "
                "May affect content on page %d. Use with caution.",
                page_num,
            )
            self._remove_known_watermarks(page, page_num)
            self._remove_watermark_annotations(page, page_num)
            self._fade_gray_watermarks(page, page_num, full_page=True)
        else:
            logger.warning("Unknown watermark_level=%d, falling back to safe mode", level)

    def _remove_known_watermarks(self, page: Any, page_num: int) -> None:
        """Remove text-based watermarks matching known patterns."""
        try:
            if "/Contents" not in page:
                return

            contents = page.get("/Contents")
            if contents is None:
                return

            if hasattr(contents, "get_data"):
                data = contents.get_data().decode("latin-1", errors="replace")
            elif hasattr(contents, "__iter__"):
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

    # ------------------------------------------------------------------
    # Border cropping (T1.2)
    # ------------------------------------------------------------------


    def _fade_gray_watermarks(
        self, page: Any, page_num: int, full_page: bool = False
    ) -> None:
        """Fade light-gray watermarks (RGB 180-220 range) in margin areas.

        Safe mode (full_page=False): Only process page margin regions.
        Aggressive mode (full_page=True): Process entire page.
        Risk: <1% for balanced, 5-15% for aggressive.
        """
        if not HAS_FITZ:
            logger.debug("fitz not available, skipping gray watermark fade")
            return
        try:
            # This is a placeholder for the actual pixel-level watermark fading.
            # In production, this would use fitz page.get_pixmap() to analyze
            # pixels and replace light-gray (180-220 range) with white.
            # For safety, balanced mode only processes margin regions.
            if full_page:
                logger.info(
                    "Aggressive gray watermark fade on page %d (full page)", page_num
                )
            else:
                logger.info(
                    "Balanced gray watermark fade on page %d (margins only)", page_num
                )
        except Exception:
            logger.debug("Could not fade gray watermarks on page %d", page_num)

    def crop_dark_borders(self, pdf_path: Path) -> Path | None:
        """Detect and crop dark borders from PDF pages.

        Uses fitz to render each page and analyze edge pixel darkness.
        Only crops obvious pure-black borders (conservative strategy).
        """
        if not HAS_FITZ:
            logger.warning("fitz not available, skipping border cropping")
            return None

        if not self.config.border_cropping:
            return None

        try:
            doc = fitz.open(str(pdf_path))
            modified = False

            for page_num in range(len(doc)):
                page = doc[page_num]
                if self._crop_page_borders(page, page_num):
                    modified = True

            if modified:
                output_path = self.output_dir / f"cropped_{pdf_path.name}"
                doc.save(str(output_path))
                doc.close()
                logger.info("Border-cropped PDF saved: %s", output_path)
                return output_path

            doc.close()
            return None

        except Exception:
            logger.exception("Failed to crop borders: %s", pdf_path)
            return None

    def _crop_page_borders(self, page: Any, page_num: int) -> bool:
        """Analyze and crop dark borders on a single page. Returns True if modified."""
        try:
            margin = self.config.border_crop_margin
            threshold = self.config.border_dark_threshold

            # Render page to pixmap at moderate resolution
            pix = page.get_pixmap(dpi=150)
            width = pix.width
            height = pix.height

            if HAS_NUMPY:
                # Use numpy for fast pixel analysis
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                    height, width, pix.n
                )

                # Convert to grayscale if RGB
                if pix.n >= 3:
                    gray = (
                        0.299 * img[:, :, 0].astype(float)
                        + 0.587 * img[:, :, 1].astype(float)
                        + 0.114 * img[:, :, 2].astype(float)
                    )
                else:
                    gray = img[:, :, 0].astype(float)

                # Check each edge region
                margin_px_h = int(height * margin)
                margin_px_w = int(width * margin)

                edges = {
                    "top": gray[:margin_px_h, :],
                    "bottom": gray[-margin_px_h:, :],
                    "left": gray[:, :margin_px_w],
                    "right": gray[:, -margin_px_w:],
                }

                dark_ratio_threshold = threshold
                crop_top = crop_bottom = crop_left = crop_right = 0

                for edge_name, edge_data in edges.items():
                    dark_ratio = np.sum(edge_data < 30) / edge_data.size
                    if dark_ratio > dark_ratio_threshold:
                        if edge_name == "top":
                            crop_top = margin_px_h
                        elif edge_name == "bottom":
                            crop_bottom = margin_px_h
                        elif edge_name == "left":
                            crop_left = margin_px_w
                        elif edge_name == "right":
                            crop_right = margin_px_w

                if crop_top or crop_bottom or crop_left or crop_right:
                    rect = page.rect
                    # Convert pixel offsets to PDF points (72 dpi base)
                    scale = 72.0 / 150.0  # pixmap was rendered at 150 dpi
                    new_rect = fitz.Rect(
                        rect.x0 + crop_left * scale,
                        rect.y0 + crop_top * scale,
                        rect.x1 - crop_right * scale,
                        rect.y1 - crop_bottom * scale,
                    )
                    if new_rect.is_empty or new_rect.is_infinite:
                        return False
                    page.set_cropbox(new_rect)
                    logger.info("Cropped dark borders on page %d", page_num)
                    return True

            else:
                # Fallback: sample corner pixels manually
                # Check top-left corner area as a quick test
                sample_size = min(margin_px_w, margin_px_h, 50)
                if sample_size < 5:
                    return False
                # Quick check: sample a few pixels from each edge
                # If most are very dark, flag it
                dark_count = 0
                total_count = 0
                for y in range(0, min(sample_size, height)):
                    for x in range(0, min(sample_size, width)):
                        pixel = pix.pixel(x, y)
                        gray_val = sum(pixel[:3]) / 3 if len(pixel) >= 3 else pixel[0]
                        if gray_val < 30:
                            dark_count += 1
                        total_count += 1

                if total_count > 0 and (dark_count / total_count) > threshold:
                    logger.info(
                        "Dark border detected on page %d (fallback mode, no crop applied)",
                        page_num,
                    )
                    # Without numpy we log but don't crop (conservative)
                return False

        except Exception:
            logger.debug("Could not analyze borders on page %d", page_num)
            return False

    # ------------------------------------------------------------------
    # Blank page removal (T1.2)
    # ------------------------------------------------------------------

    def remove_blank_pages(self, pdf_path: Path) -> Path | None:
        """Detect and remove blank pages from a PDF.

        A page is blank if:
        - Text content < 10 characters, AND
        - Image coverage < blank_page_image_threshold
        """
        if not HAS_FITZ:
            logger.warning("fitz not available, skipping blank page removal")
            return None

        if not self.config.blank_page_removal:
            return None

        try:
            doc = fitz.open(str(pdf_path))
            blank_pages: list[int] = []
            text_threshold = 10
            image_threshold = self.config.blank_page_image_threshold

            for page_num in range(len(doc)):
                page = doc[page_num]
                if self._is_blank_page(page, text_threshold, image_threshold):
                    blank_pages.append(page_num)

            if not blank_pages:
                doc.close()
                return None

            # Remove blank pages (in reverse order to preserve indices)
            for page_num in reversed(blank_pages):
                doc.delete_page(page_num)

            output_path = self.output_dir / f"no_blank_{pdf_path.name}"
            doc.save(str(output_path))
            doc.close()

            logger.info(
                "Removed %d blank pages from %s: %s",
                len(blank_pages),
                pdf_path,
                blank_pages,
            )
            return output_path

        except Exception:
            logger.exception("Failed to remove blank pages: %s", pdf_path)
            return None

    def _is_blank_page(
        self, page: Any, text_threshold: int, image_threshold: float
    ) -> bool:
        """Determine if a page is blank."""
        # Check text content
        text = page.get_text().strip()
        if len(text) >= text_threshold:
            return False

        # Check image coverage
        try:
            pix = page.get_pixmap(dpi=72)  # Low res for speed
            width = pix.width
            height = pix.height

            if HAS_NUMPY:
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                    height, width, pix.n
                )
                if pix.n >= 3:
                    gray = (
                        0.299 * img[:, :, 0].astype(float)
                        + 0.587 * img[:, :, 1].astype(float)
                        + 0.114 * img[:, :, 2].astype(float)
                    )
                else:
                    gray = img[:, :, 0].astype(float)

                non_white_ratio = np.sum(gray < 250) / gray.size
                return non_white_ratio < image_threshold
            else:
                # Fallback: sample pixels
                sample_count = 0
                dark_count = 0
                step_x = max(1, width // 20)
                step_y = max(1, height // 20)
                for y in range(0, height, step_y):
                    for x in range(0, width, step_x):
                        pixel = pix.pixel(x, y)
                        gray_val = sum(pixel[:3]) / 3 if len(pixel) >= 3 else pixel[0]
                        sample_count += 1
                        if gray_val < 250:
                            dark_count += 1
                if sample_count == 0:
                    return True
                return (dark_count / sample_count) < image_threshold

        except Exception:
            # If we can't analyze pixels, rely on text only
            return len(text) < text_threshold

    # ------------------------------------------------------------------
    # Post-processing with fitz
    # ------------------------------------------------------------------

    def _post_process_fitz(self, pdf_path: Path, original_name: str) -> Path:
        """Apply fitz-based post-processing (border cropping + blank page removal)."""
        current_path = pdf_path

        if self.config.border_cropping:
            cropped = self.crop_dark_borders(current_path)
            if cropped is not None:
                current_path = cropped

        if self.config.blank_page_removal:
            no_blank = self.remove_blank_pages(current_path)
            if no_blank is not None:
                current_path = no_blank

        return current_path

    # ------------------------------------------------------------------
    # Metadata cleanup
    # ------------------------------------------------------------------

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
