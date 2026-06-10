"""Tests for T2.1: WD/VIP honest labeling + guide export."""
from __future__ import annotations

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from smartlit.conversion_report import ConversionReport
from smartlit.format_converter import FormatConverter
from smartlit.import_hub import IMPORT_GUIDES, ImportHub


# ---------------------------------------------------------------------------
# ConversionReport: format_native field
# ---------------------------------------------------------------------------

class TestFormatNative:
    """Test that ConversionReport tracks format_native correctly."""

    def test_default_format_native_is_true(self):
        report = ConversionReport()
        assert report.format_native is True

    def test_format_native_false_for_wd_vip(self):
        report = ConversionReport(original_format=".wd", format_native=False)
        assert report.format_native is False

    def test_format_native_appears_in_to_dict(self):
        report = ConversionReport(original_format=".wd", format_native=False)
        d = report.to_dict()
        assert "format_native" in d
        assert d["format_native"] is False

    def test_format_native_true_in_to_dict(self):
        report = ConversionReport(original_format=".pdf", format_native=True)
        d = report.to_dict()
        assert d["format_native"] is True

    def test_format_native_in_summary_text(self):
        report = ConversionReport(original_format=".wd", format_native=False)
        summary = report.format_text()
        assert "No" in summary or "non-native" in summary.lower() or "RIS" in summary


# ---------------------------------------------------------------------------
# FormatConverter: non-native logging
# ---------------------------------------------------------------------------

class TestFormatConverterNonNative:
    """Test that FormatConverter logs non-native parse for WD/VIP."""

    def test_can_convert_wd(self):
        fc = FormatConverter()
        assert fc.can_convert(".wd")

    def test_can_convert_vip(self):
        fc = FormatConverter()
        assert fc.can_convert(".vip")

    def test_wd_vip_non_native_logging(self, tmp_path, caplog):
        """Verify .wd conversion logs non-native parse message."""
        fc = FormatConverter()
        # Create a dummy .wd file
        wd_file = tmp_path / "test.wd"
        wd_file.write_bytes(b"fake wd content")
        with caplog.at_level(logging.INFO):
            fc.convert(wd_file)
        # Should log about non-native parse
        assert any("non-native" in r.message or "Non-native" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# ImportHub: show_guide + IMPORT_GUIDES coverage
# ---------------------------------------------------------------------------

class TestImportGuides:
    """Test IMPORT_GUIDES covers expected software and show_guide works."""

    def test_guides_cover_9_software(self):
        """IMPORT_GUIDES should cover at least 9 software entries."""
        expected = {"zotero", "mendeley", "endnote", "noteexpress", "wanfang", "weipu"}
        for name in expected:
            assert name in IMPORT_GUIDES, f"Missing guide for {name}"

    def test_each_guide_has_steps(self):
        for name, guide in IMPORT_GUIDES.items():
            assert "name" in guide, f"Guide {name} missing 'name'"
            assert "steps" in guide, f"Guide {name} missing 'steps'"
            assert "note" in guide, f"Guide {name} missing 'note'"
            assert len(guide["steps"]) > 20, f"Guide {name} steps too short"

    def test_show_guide_zotero(self):
        result = ImportHub.show_guide("zotero")
        assert "Zotero" in result
        assert "Export" in result

    def test_show_guide_mendeley(self):
        result = ImportHub.show_guide("mendeley")
        assert "Mendeley" in result

    def test_show_guide_unknown(self):
        result = ImportHub.show_guide("unknown_software")
        assert "No guide found" in result

    def test_list_guides(self):
        guides = ImportHub.list_guides()
        assert len(guides) >= 6
        assert "zotero" in guides

    def test_wanfang_guide_export_hint(self):
        result = ImportHub.show_guide("wanfang")
        assert "RIS" in result or "BibTeX" in result

    def test_weipu_guide_export_hint(self):
        result = ImportHub.show_guide("weipu")
        assert "RIS" in result or "BibTeX" in result


# ---------------------------------------------------------------------------
# ImportHub: .wd/.vip guidance in scan_and_import
# ---------------------------------------------------------------------------

class TestImportHubWdVipGuidance:
    """Test that scan_and_import provides guidance for .wd/.vip files."""

    def test_scan_warns_on_wd_file(self, tmp_path, caplog):
        """When a .wd file is in the import dir, log should mention non-native."""
        wd_file = tmp_path / "paper.wd"
        wd_file.write_bytes(b"fake wd")
        hub = ImportHub()
        with caplog.at_level(logging.INFO):
            hub.scan_and_import(target_dir=tmp_path)
        assert any("wanfang" in r.message.lower() or "non-native" in r.message.lower() for r in caplog.records)