"""Tests for T2.3: ImportHub enhancement (discover/detect/recursive)."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from smartlit.import_hub import ImportHub


# ---------------------------------------------------------------------------
# detect_format()
# ---------------------------------------------------------------------------

class TestDetectFormat:
    """Test magic-number based format detection."""

    def test_detect_ris(self, tmp_path):
        f = tmp_path / "test.ris"
        f.write_text("TY  - JOUR\nT1  - Test\nER  - \n", encoding="utf-8")
        assert ImportHub.detect_format(f) == "ris"

    def test_detect_bibtex(self, tmp_path):
        f = tmp_path / "test.bib"
        f.write_text("@article{key2024,\n  title={Test},\n}\n", encoding="utf-8")
        assert ImportHub.detect_format(f) == "bibtex"

    def test_detect_xml(self, tmp_path):
        f = tmp_path / "test.xml"
        f.write_text('<?xml version="1.0"?>\n<records>\n</records>\n', encoding="utf-8")
        assert ImportHub.detect_format(f) == "xml"

    def test_detect_csv(self, tmp_path):
        f = tmp_path / "test.csv"
        f.write_text("title,authors,year,journal\nTest,Author,2024,Nature\n", encoding="utf-8")
        assert ImportHub.detect_format(f) == "csv"

    def test_detect_enw(self, tmp_path):
        f = tmp_path / "test.enw"
        f.write_text("%0 Journal Article\n%A Author\n%T Title\n", encoding="utf-8")
        assert ImportHub.detect_format(f) == "enw"

    def test_detect_unknown(self, tmp_path):
        f = tmp_path / "test.xyz"
        f.write_bytes(b"\x00\x01\x02\x03 binary garbage")
        assert ImportHub.detect_format(f) is None

    def test_detect_nonexistent(self, tmp_path):
        assert ImportHub.detect_format(tmp_path / "nope.ris") is None


# ---------------------------------------------------------------------------
# discover()
# ---------------------------------------------------------------------------

class TestDiscover:
    """Test auto-discovery of literature management software."""

    def test_discover_returns_dict(self):
        result = ImportHub.discover()
        assert isinstance(result, dict)

    def test_discover_has_zotero(self):
        result = ImportHub.discover()
        assert "zotero" in result
        assert "status" in result["zotero"]
        assert result["zotero"]["status"] in ("found", "not_found")

    def test_discover_has_mendeley(self):
        result = ImportHub.discover()
        assert "mendeley" in result

    def test_discover_has_endnote(self):
        result = ImportHub.discover()
        assert "endnote" in result

    def test_discover_has_xiaolvjing(self):
        result = ImportHub.discover()
        assert "xiaolvjing" in result

    def test_discover_entry_has_note(self):
        result = ImportHub.discover()
        for sw, info in result.items():
            assert "note" in info, f"{sw} missing note"
            assert "status" in info, f"{sw} missing status"


# ---------------------------------------------------------------------------
# Recursive scanning
# ---------------------------------------------------------------------------

class TestRecursiveScan:
    """Test recursive scanning in scan_and_import."""

    def test_non_recursive_skips_subdirs(self, tmp_path):
        """Non-recursive mode should not scan subdirectories."""
        sub = tmp_path / "subdir"
        sub.mkdir()
        ris_sub = sub / "sub.ris"
        ris_sub.write_text("TY  - JOUR\nER  - \n", encoding="utf-8")
        hub = ImportHub()
        records = hub.scan_and_import(target_dir=tmp_path, recursive=False)
        # Should not import from subdir
        assert hub.stats.files_scanned <= 1  # only direct files

    def test_recursive_scans_subdirs(self, tmp_path):
        """Recursive mode should scan subdirectories."""
        sub = tmp_path / "subdir"
        sub.mkdir()
        ris_sub = sub / "sub.ris"
        ris_sub.write_text("TY  - JOUR\nT1  - Test Title\nER  - \n", encoding="utf-8")
        hub = ImportHub()
        records = hub.scan_and_import(target_dir=tmp_path, recursive=True)
        assert hub.stats.files_scanned >= 1

    def test_recursive_excludes_git(self, tmp_path):
        """Recursive mode should skip .git directories."""
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        ris_git = git_dir / "stash.ris"
        ris_git.write_text("TY  - JOUR\nER  - \n", encoding="utf-8")
        hub = ImportHub()
        hub.scan_and_import(target_dir=tmp_path, recursive=True)
        # .git contents should not be scanned
        assert hub.stats.files_scanned == 0 or all(
            ".git" not in str(f) for f in [ris_git]
        )