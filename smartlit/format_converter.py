"""Format conversion module for SmartLit.

3-tier degradation strategy for CAJ/NH/KDH/DOCX → PDF:
  Tier 1 (Native parse): Library-based conversion
  Tier 2 (Virtual print): Shell out to LibreOffice
  Tier 3 (Manual tag):    Create stub PDF with metadata
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import ClassVar

from smartlit.config import ConverterConfig
from smartlit.conversion_report import AnomalyLevel, ConversionReport, ConversionStatus
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.format_converter")

# Optional library imports
try:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas as rl_canvas

    HAS_REPORTLAB = True
except ImportError:
    A4 = (595.27, 841.89)
    rl_canvas = None
    HAS_REPORTLAB = False

try:
    from docx import Document as DocxDocument

    HAS_PYTHON_DOCX = True
except ImportError:
    DocxDocument = None
    HAS_PYTHON_DOCX = False


class FormatConverter:
    """Convert CAJ/NH/KDH/DOCX files to PDF using a 3-tier degradation strategy."""

    SUPPORTED_FORMATS: ClassVar[set[str]] = {".caj", ".nh", ".kdh", ".docx", ".wd", ".vip"}

    def __init__(self, config: ConverterConfig | None = None) -> None:
        self.config = config or ConverterConfig()
        self.output_dir = Path(self.config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def can_convert(self, format: str) -> bool:
        """Return True if *format* (e.g. '.docx') is a supported conversion source."""
        return format.lower() in self.SUPPORTED_FORMATS

    def convert(
        self, file_path: Path, *, allow_stub: bool = True, output_id: str | None = None
    ) -> Path | None:
        """Convert *file_path* to PDF and return the output path, or ``None`` on failure.

        A standalone conversion can generate a manual-conversion notice; callers
        consuming the output as a paper must pass allow_stub=False.
        """
        file_path = Path(file_path)
        ext = file_path.suffix.lower()

        if not self.can_convert(ext):
            logger.warning("Unsupported format for conversion: %s", ext)
            return None

        if not file_path.exists():
            logger.error("File not found: %s", file_path)
            return None

        if not self.config.enabled:
            logger.info("Format conversion is disabled")
            return None

        if output_id is not None and not output_id.isalnum():
            raise ValueError("Conversion output ID must be alphanumeric")
        output_path = self.output_dir / f"{output_id or file_path.stem}.pdf"

        # Non-native format annotation for .wd/.vip
        if ext in (".wd", ".vip"):
            source_name = "Wanfang" if ext == ".wd" else "Weipu"
            logger.info(
                "Converting %s via non-native parse (%s format). "
                "Consider exporting to RIS/BibTeX from %s for better results.",
                file_path.name, source_name, source_name,
            )

        # Tier 1 – Native parse
        result = self._tier1_native(file_path, output_path, ext)
        if result is not None:
            logger.info("Tier 1 (native) succeeded for %s → %s", file_path, result)
            return result

        # Tier 2 – Virtual print (LibreOffice)
        result = self._tier2_libreoffice(file_path, output_path)
        if result is not None:
            logger.info("Tier 2 (LibreOffice) succeeded for %s → %s", file_path, result)
            return result

        # Tier 3 – Stub PDF
        if allow_stub and self.config.fallback_to_stub:
            result = self._tier3_stub(file_path, output_path, ext)
            if result is not None:
                logger.info("Tier 3 (stub) created for %s → %s", file_path, result)
                return result

        logger.error("All conversion tiers failed for %s", file_path)
        return None

    # ------------------------------------------------------------------
    # Tier 1 – Native library conversion
    # ------------------------------------------------------------------

    def _tier1_native(
        self, file_path: Path, output_path: Path, ext: str
    ) -> Path | None:
        """Attempt conversion using Python libraries."""
        try:
            if ext == ".docx":
                return self._convert_docx_native(file_path, output_path)
            if ext == ".caj":
                return self._convert_caj_native(file_path, output_path)
            if ext in (".nh", ".kdh"):
                return self._convert_rare_native(file_path, output_path, ext)
            if ext in (".wd", ".vip"):
                return self._convert_proprietary_native(file_path, output_path, ext)
        except Exception:
            logger.debug("Tier 1 native conversion failed for %s", file_path, exc_info=True)
        return None

    def _convert_proprietary_native(
        self, file_path: Path, output_path: Path, ext: str
    ) -> Path | None:
        """Handle proprietary formats (.wd/.vip) with user guidance."""
        source_name = "Wanfang" if ext == ".wd" else "Weipu"
        guide_url = (
            "https://www.wanfangdata.com.cn" if ext == ".wd"
            else "https://www.cqvip.com"
        )
        logger.info(
            "Proprietary format %s detected (%s). "
            "No native parser available. Tier 2 (LibreOffice) will be tried next.",
            ext, source_name,
        )
        logger.info(
            "Recommended: Export RIS/BibTeX from %s and place in scan directory.", guide_url,
        )
        # Return None to fall through to Tier 2
        return None

    def create_guidance_report(
        self,
        file_path: Path,
        ext: str,
        report: ConversionReport | None = None,
    ) -> ConversionReport:
        """Create a conversion report with NEEDS_MANUAL guidance for proprietary formats."""
        from smartlit.conversion_report import ConversionReport as CR
        if report is None:
            report = CR(
                file_id=str(file_path.stem),
                original_path=str(file_path),
                original_format=ext,
            )
        source_name = "Wanfang" if ext == ".wd" else "Weipu"
        guide_url = (
            "https://www.wanfangdata.com.cn" if ext == ".wd"
            else "https://www.cqvip.com"
        )
        report.conversion_status = ConversionStatus.NEEDS_MANUAL
        report.add_anomaly(
            AnomalyLevel.INFO,
            "conversion",
            f"{ext} is a proprietary {source_name} format with no native parser. "
            f"Please export RIS/BibTeX from {guide_url} and place in scan directory.",
            {"source": source_name, "format": ext, "guide_url": guide_url},
        )
        return report

    def _convert_docx_native(
        self, file_path: Path, output_path: Path
    ) -> Path | None:
        """DOCX → PDF via python-docx + reportlab."""
        if not (HAS_PYTHON_DOCX and HAS_REPORTLAB):
            logger.debug("python-docx or reportlab not available for native DOCX conversion")
            return None

        try:
            doc = DocxDocument(str(file_path))
            c = rl_canvas.Canvas(str(output_path), pagesize=A4)
            width, height = A4
            y = height - 40  # start near top

            for para in doc.paragraphs:
                text = para.text.strip()
                if not text:
                    y -= 12
                    continue
                # Simple text rendering
                c.setFont("Helvetica", 10)
                # Word-wrap roughly
                max_chars = int(width / 5.5)
                while text:
                    line = text[:max_chars]
                    text = text[max_chars:]
                    if y < 40:
                        c.showPage()
                        y = height - 40
                    c.drawString(40, y, line)
                    y -= 14

            c.save()
            return output_path
        except Exception:
            logger.debug("DOCX native conversion error", exc_info=True)
            return None

    def _convert_caj_native(
        self, file_path: Path, output_path: Path
    ) -> Path | None:
        """CAJ → PDF via caj2pdf CLI subprocess.

        Detects CAJ variant first (7.x/6.x/ZIP/encrypted) and
        only attempts native conversion for supported versions.
        Unsupported variants get guidance in the conversion report.
        """
        try:
            from smartlit.parsers.caj_parser import detect_caj_variant, get_conversion_guidance
            variant = detect_caj_variant(file_path)
            if variant is not None:
                logger.info("CAJ variant: %s (supported=%s)", variant.name, variant.is_supported)
                if not variant.is_supported:
                    guidance = get_conversion_guidance(variant)
                    logger.warning("Unsupported CAJ variant: %s — %s", variant.name, guidance)
                    return None
        except ImportError:
            logger.debug("CAJ parser not available, proceeding without variant detection")

        caj2pdf_path = self._find_caj2pdf()
        if caj2pdf_path is None:
            logger.debug("caj2pdf not found, skipping native CAJ conversion")
            return None

        try:
            # The original CLI uses fixed scratch names in its working directory.
            # Treat only a newly written output from this invocation as success.
            with tempfile.TemporaryDirectory(dir=output_path.parent) as work_dir:
                temporary_output = Path(work_dir).resolve() / "converted.pdf"
                cmd = [
                    str(caj2pdf_path.resolve()), "convert", str(file_path.resolve()),
                    "-o", str(temporary_output),
                ]
                result = subprocess.run(
                    cmd, cwd=work_dir, capture_output=True, timeout=120, check=False,
                )
                if result.returncode == 0 and temporary_output.is_file():
                    temporary_output.replace(output_path)
                    logger.info("caj2pdf converted %s → %s", file_path.name, output_path)
                    return output_path

                logger.debug(
                    "caj2pdf failed (rc=%d): %s",
                    result.returncode, result.stderr.decode(errors="replace")[:500],
                )
        except FileNotFoundError:
            logger.debug("caj2pdf binary not found")
        except subprocess.TimeoutExpired:
            logger.warning("caj2pdf timed out for %s", file_path)
        except Exception:
            logger.debug("caj2pdf conversion error", exc_info=True)

        return None

    def _find_caj2pdf(self) -> Path | None:
        """Locate the caj2pdf binary."""
        if self.config.caj2pdf_path:
            p = Path(self.config.caj2pdf_path)
            if p.exists():
                return p
            logger.warning("Configured caj2pdf path not found: %s", p)
            return None

        # Try common name
        found = shutil.which("caj2pdf")
        if found:
            return Path(found)
        return None

    def _convert_rare_native(
        self, file_path: Path, output_path: Path, ext: str
    ) -> Path | None:
        """NH/KDH → PDF (very rare formats, no reliable parser)."""
        logger.debug("No native parser available for %s files", ext)
        return None

    # ------------------------------------------------------------------
    # Tier 2 – LibreOffice headless conversion
    # ------------------------------------------------------------------

    def _tier2_libreoffice(
        self, file_path: Path, output_path: Path
    ) -> Path | None:
        """Shell out to LibreOffice for conversion."""
        lo_path = self._find_libreoffice()
        if lo_path is None:
            logger.debug("LibreOffice not found, skipping Tier 2")
            return None

        try:
            with tempfile.TemporaryDirectory(dir=output_path.parent) as work_dir:
                work_path = Path(work_dir).resolve()
                cmd = [
                    str(lo_path),
                    f"-env:UserInstallation={(work_path / 'profile').as_uri()}",
                    "--headless", "--convert-to", "pdf",
                    "--outdir", str(work_path), str(file_path.resolve()),
                ]
                result = subprocess.run(
                    cmd, capture_output=True, timeout=120, check=False,
                )
                # LibreOffice always names the PDF after the input.
                produced = work_path / f"{file_path.stem}.pdf"
                if result.returncode == 0 and produced.is_file():
                    produced.replace(output_path)
                    return output_path
                logger.debug(
                    "LibreOffice conversion failed (rc=%d): %s",
                    result.returncode, result.stderr.decode(errors="replace")[:500],
                )
        except FileNotFoundError:
            logger.debug("LibreOffice binary not found at %s", lo_path)
        except subprocess.TimeoutExpired:
            logger.warning("LibreOffice conversion timed out for %s", file_path)
        except Exception:
            logger.debug("LibreOffice conversion error", exc_info=True)
        return None

    def _find_libreoffice(self) -> Path | None:
        """Locate the LibreOffice binary."""
        if self.config.libreoffice_path:
            p = Path(self.config.libreoffice_path)
            if p.exists():
                return p
            logger.warning("Configured LibreOffice path not found: %s", p)
            return None

        # Try common names
        for name in ("libreoffice", "soffice"):
            found = shutil.which(name)
            if found:
                return Path(found)
        return None

    # ------------------------------------------------------------------
    # Tier 3 – Stub PDF
    # ------------------------------------------------------------------

    def _tier3_stub(
        self, file_path: Path, output_path: Path, ext: str
    ) -> Path | None:
        """Create a minimal stub PDF indicating manual conversion is needed."""
        if not HAS_REPORTLAB:
            logger.warning(
                "reportlab not available – cannot create stub PDF for %s", file_path
            )
            return None

        try:
            c = rl_canvas.Canvas(str(output_path), pagesize=A4)
            width, height = A4

            c.setFont("Helvetica-Bold", 16)
            c.drawString(72, height - 72, "Manual Conversion Required")

            c.setFont("Helvetica", 11)
            y = height - 110
            lines = [
                f"Original file: {file_path.name}",
                f"Format: {ext}",
                "",
                "This file could not be automatically converted to PDF.",
                "Please convert it manually and replace this stub.",
                "",
                "Possible actions:",
                "  1. Open in the native application and 'Print to PDF'",
                "  2. Use an online conversion service",
                "  3. Install LibreOffice for automatic conversion",
            ]
            for line in lines:
                c.drawString(72, y, line)
                y -= 16

            c.save()
            return output_path
        except Exception:
            logger.debug("Stub PDF creation failed", exc_info=True)
            return None
