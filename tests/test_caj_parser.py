"""Tests for CAJ parser variant detection (P0-9)."""
import struct
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from smartlit.parsers.caj_parser import (
    CAJVariant,
    detect_caj_variant,
    get_conversion_guidance,
    _detect_version,
    _detect_encryption,
)


def _write_caj(path: Path, header: bytes):
    """Write a fake CAJ file with the given header bytes."""
    data = header + b"\x00" * 512
    path.write_bytes(data)


def _write_zip_caj(path: Path, inner_header: bytes):
    """Write a ZIP-wrapped CAJ file (uncompressed so inner data is readable)."""
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        zf.writestr("content.caj", inner_header + b"\x00" * 256)
    path.write_bytes(buf.getvalue())


class TestCAJVariant:
    def test_supported_7x(self):
        v = CAJVariant("CAJ 7.x", "7.x", False, False)
        assert v.is_supported is True

    def test_encrypted_not_supported(self):
        v = CAJVariant("CAJ 7.x", "7.x", True, False)
        assert v.is_supported is False

    def test_6x_not_supported(self):
        v = CAJVariant("CAJ 6.x", "6.x", False, False)
        assert v.is_supported is False

    def test_to_dict(self):
        v = CAJVariant("CAJ 7.x", "7.x", True, True)
        d = v.to_dict()
        assert d["name"] == "CAJ 7.x"
        assert d["version"] == "7.x"
        assert d["is_encrypted"] is True
        assert d["is_zip"] is True

    def test_to_dict_unsupported(self):
        v = CAJVariant("CAJ 6.x", "6.x", True, False)
        d = v.to_dict()
        assert d["is_supported"] is False


class TestDetectCAJVariant:
    def test_nonexistent_file(self, tmp_path):
        result = detect_caj_variant(tmp_path / "nonexistent.caj")
        assert result is None

    def test_wrong_extension(self, tmp_path):
        p = tmp_path / "test.pdf"
        p.write_bytes(b"\x03\x00\x00\x00CAJ\x00" * 20)
        assert detect_caj_variant(p) is None

    def test_7x_detection(self, tmp_path):
        p = tmp_path / "test.caj"
        _write_caj(p, b"\x03\x00\x00\x00CAJ")
        result = detect_caj_variant(p)
        assert result is not None
        assert result.version == "7.x"
        assert result.is_supported is True

    def test_6x_detection(self, tmp_path):
        p = tmp_path / "test.caj"
        _write_caj(p, b"\x02\x00\x00\x00CAJ")
        result = detect_caj_variant(p)
        assert result is not None
        assert result.version == "6.x"

    def test_zip_caj_detection(self, tmp_path):
        p = tmp_path / "test.caj"
        _write_zip_caj(p, b"\x03\x00\x00\x00CAJ")
        result = detect_caj_variant(p)
        assert result is not None
        assert result.is_zip is True

    def test_encrypted_detection(self, tmp_path):
        p = tmp_path / "test.caj"
        # Write high-entropy (random-like) header to trigger encryption heuristic
        import os
        random_header = os.urandom(64)
        _write_caj(p, random_header)
        result = detect_caj_variant(p)
        # May be None if version can't be detected, or may detect encryption
        if result is not None:
            assert result.is_encrypted is True

    def test_small_file_returns_none(self, tmp_path):
        p = tmp_path / "test.caj"
        p.write_bytes(b"tiny")
        assert detect_caj_variant(p) is None

    def test_nh_extension(self, tmp_path):
        p = tmp_path / "test.nh"
        _write_caj(p, b"\x03\x00\x00\x00CAJ")
        result = detect_caj_variant(p)
        assert result is not None


class TestGetConversionGuidance:
    def test_supported_variant_guidance(self):
        v = CAJVariant("CAJ 7.x", "7.x", False, False)
        g = get_conversion_guidance(v)
        assert "native conversion" in g

    def test_encrypted_guidance(self):
        v = CAJVariant("CAJ 7.x", "7.x", True, False)
        g = get_conversion_guidance(v)
        assert "encrypted" in g.lower()

    def test_6x_guidance(self):
        v = CAJVariant("CAJ 6.x", "6.x", False, False)
        g = get_conversion_guidance(v)
        assert "6.x" in g

    def test_unknown_guidance(self):
        v = CAJVariant("CAJ unknown", "unknown", False, False)
        g = get_conversion_guidance(v)
        assert "CAJViewer" in g


class TestDetectEncryption:
    def test_low_entropy_not_encrypted(self, tmp_path):
        # Structured data with repeating pattern = low entropy
        header = b"\x00\x01\x02\x03" * 16
        assert _detect_encryption(header) is False

    def test_high_entropy_is_encrypted(self, tmp_path):
        # Generate random bytes without null bytes (to trigger both heuristics)
        import random
        header = bytes(random.randint(1, 255) for _ in range(64))
        assert _detect_encryption(header) is True


class TestDetectVersion:
    def test_7x_signature(self):
        header = b"\x00" * 8 + b"\x03\x00\x00\x00CAJ" + b"\x00" * 100
        assert _detect_version(header, is_zip=False) == "7.x"

    def test_6x_signature(self):
        header = b"\x00" * 4 + b"\x02\x00\x00\x00CAJ" + b"\x00" * 100
        assert _detect_version(header, is_zip=False) == "6.x"

    def test_unknown_without_signature(self):
        header = b"\x00" * 200
        assert _detect_version(header, is_zip=False) == "unknown"
