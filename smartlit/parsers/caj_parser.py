"""CAJ format parser for SmartLit (P0-9).

Detects CAJ file variants (7.x, 6.x, ZIP-wrapped, encrypted) and routes
to the appropriate conversion path. Non-7.x variants receive automatic
degradation guidance to help users convert via CAJViewer or caj2pdf.
"""
from __future__ import annotations

import struct
import zipfile
from pathlib import Path

from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.parsers.caj_parser")

# CAJ 7.x magic bytes (after ZIP container header)
_CAJ7_MAGIC = b"CAJ"

# Known CAJ signature bytes
_CAJ_SIGNATURES = {
    "caj_7.x": b"\x03\x00\x00\x00CAJ",
    "caj_6.x": b"\x02\x00\x00\x00CAJ",
}


class CAJVariant:
    """Detected CAJ file variant."""

    def __init__(self, name: str, version: str, is_encrypted: bool, is_zip: bool):
        self.name = name
        self.version = version
        self.is_encrypted = is_encrypted
        self.is_zip = is_zip

    @property
    def is_supported(self) -> bool:
        """True if this variant can be natively converted."""
        return self.version == "7.x" and not self.is_encrypted

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "version": self.version,
            "is_encrypted": self.is_encrypted,
            "is_zip": self.is_zip,
            "is_supported": self.is_supported,
        }


def detect_caj_variant(file_path: str | Path) -> CAJVariant | None:
    """Detect the CAJ file variant.

    Returns None if the file is not a recognizable CAJ format.
    """
    path = Path(file_path)
    if not path.exists():
        return None

    ext = path.suffix.lower()
    if ext not in (".caj", ".nh", ".kdh"):
        return None

    try:
        with open(path, "rb") as fh:
            header = fh.read(1024)
    except OSError:
        logger.warning("Cannot read CAJ file: %s", path)
        return None

    if len(header) < 8:
        return None

    # Detect ZIP-wrapped CAJ
    is_zip = header[:2] == b"PK"

    # Detect encryption markers (simple heuristic: check for known scrambled patterns)
    is_encrypted = _detect_encryption(header)

    # Detect CAJ version
    version = _detect_version(header, is_zip)

    if version == "unknown":
        return None

    name = f"CAJ {version}" + (" (encrypted)" if is_encrypted else "") + (" [ZIP]" if is_zip else "")

    return CAJVariant(
        name=name,
        version=version,
        is_encrypted=is_encrypted,
        is_zip=is_zip,
    )


def _detect_version(header: bytes, is_zip: bool) -> str:
    """Determine CAJ version from file header bytes."""
    # Try direct signature match first
    for sig_name, sig_bytes in _CAJ_SIGNATURES.items():
        if sig_bytes in header:
            if "7.x" in sig_name:
                return "7.x"
            return "6.x"

    # Check for CAJ marker at common offsets
    for offset in (4, 8, 16, 32, 64):
        if header[offset:offset + 3] == _CAJ7_MAGIC:
            return "7.x"

    # ZIP-wrapped: look inside first local file entry
    if is_zip:
        try:
            return _probe_zip_content(header)
        except Exception:
            logger.debug("ZIP probe failed", exc_info=True)

    return "unknown"


def _probe_zip_content(header: bytes) -> str:
    """Probe inside a ZIP-wrapped CAJ for version markers."""
    # ZIP local file header: PK\x03\x04 + 26 bytes + filename + data
    # The filename length is at offset 26, extra length at 28
    if len(header) < 30:
        return "unknown"
    filename_len = struct.unpack_from("<H", header, 26)[0]
    extra_len = struct.unpack_from("<H", header, 28)[0]
    data_offset = 30 + filename_len + extra_len
    if data_offset + 8 > len(header):
        return "unknown"
    inner = header[data_offset:data_offset + 100]
    for sig_name, sig_bytes in _CAJ_SIGNATURES.items():
        if sig_bytes in inner:
            if "7.x" in sig_name:
                return "7.x"
            return "6.x"
    return "unknown"


def _detect_encryption(header: bytes) -> bool:
    """Heuristic encryption detection.

    Encrypted CAJ files typically have high byte entropy in the header
    and lack recognizable structure markers.
    """
    if len(header) < 64:
        return False
    # Check byte entropy in first 64 bytes
    unique = len(set(header[:64]))
    # True encrypted or compressed data has high uniqueness
    # (random-like distribution), while structured CAJ has lower uniqueness
    if unique > 55:
        return True
    # Another marker: no null bytes in first 64 bytes
    if b"\x00" not in header[:64]:
        return True
    return False


def get_conversion_guidance(variant: CAJVariant) -> str:
    """Return user-facing conversion guidance for a detected variant."""
    if variant.is_supported:
        return "CAJ 7.x detected — native conversion via caj2pdf CLI is available."

    parts: list[str] = []
    if variant.is_encrypted:
        parts.append(
            "This CAJ file appears to be encrypted. "
            "Open it in CAJViewer (with the correct credentials), "
            'then use File → Print → "Microsoft Print to PDF" to export.'
        )
    if variant.version == "6.x":
        parts.append(
            "CAJ 6.x format detected — not supported by caj2pdf. "
            "Use CAJViewer to export as PDF: File → Print → Microsoft Print to PDF."
        )
    if variant.is_zip and not variant.is_encrypted:
        parts.append(
            "ZIP-wrapped CAJ detected. caj2pdf may be able to convert this. "
            "If conversion fails, extract with 7-Zip and retry with the inner file."
        )
    if not parts:
        parts.append(
            "Unrecognized CAJ variant. Recommended: open in CAJViewer "
            "and print to PDF via Microsoft Print to PDF."
        )
    return " ".join(parts)
