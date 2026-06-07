"""Tests for format_converter WD/VIP support (Phase 2.2 T2.1+T2.2)."""
from __future__ import annotations

from pathlib import Path

import pytest

from smartlit.format_converter import FormatConverter
from smartlit.config import ConverterConfig


class TestWDVIPSupport:
    """Tests for .wd and .vip proprietary format handling."""

    def test_supported_formats_includes_wd_vip(self):
        assert ".wd" in FormatConverter.SUPPORTED_FORMATS
        assert ".vip" in FormatConverter.SUPPORTED_FORMATS

    def test_can_convert_wd(self):
        conv = FormatConverter()
        assert conv.can_convert(".wd")
        assert conv.can_convert(".WD")  # case insensitive

    def test_can_convert_vip(self):
        conv = FormatConverter()
        assert conv.can_convert(".vip")
        assert conv.can_convert(".VIP")

    def test_wd_returns_none_native(self, tmp_path):
        """Tier 1 should return None for .wd (no native parser)."""
        conv = FormatConverter()
        wd_file = tmp_path / "test.wd"
        wd_file.write_bytes(b"\x00\x01\x02\x03")
        # _tier1_native should return None
        result = conv._tier1_native(wd_file, tmp_path / "test.pdf", ".wd")
        assert result is None

    def test_vip_returns_none_native(self, tmp_path):
        """Tier 1 should return None for .vip (no native parser)."""
        conv = FormatConverter()
        vip_file = tmp_path / "test.vip"
        vip_file.write_bytes(b"\x00\x01\x02\x03")
        result = conv._tier1_native(vip_file, tmp_path / "test.pdf", ".vip")
        assert result is None

    def test_wd_convert_falls_through_tiers(self, tmp_path):
        """Convert should try all tiers for .wd and eventually return None or stub."""
        cfg = ConverterConfig(
            fallback_to_stub=False,
            enabled=True,
        )
        conv = FormatConverter(config=cfg)
        wd_file = tmp_path / "test.wd"
        wd_file.write_bytes(b"\x00\x01\x02\x03")
        # Without stub fallback and no LibreOffice, should return None
        result = conv.convert(wd_file)
        assert result is None

    def test_create_guidance_report_wd(self, tmp_path):
        conv = FormatConverter()
        wd_file = tmp_path / "test.wd"
        wd_file.write_bytes(b"\x00\x01")
        report = conv.create_guidance_report(wd_file, ".wd")
        assert report.conversion_status.value == "needs_manual"
        assert len(report.anomalies) == 1
        assert "wanfangdata" in report.anomalies[0].details["guide_url"]

    def test_create_guidance_report_vip(self, tmp_path):
        conv = FormatConverter()
        vip_file = tmp_path / "test.vip"
        vip_file.write_bytes(b"\x00\x01")
        report = conv.create_guidance_report(vip_file, ".vip")
        assert report.conversion_status.value == "needs_manual"
        assert "cqvip" in report.anomalies[0].details["guide_url"]

    def test_guidance_report_anomaly_level(self, tmp_path):
        conv = FormatConverter()
        wd_file = tmp_path / "test.wd"
        wd_file.write_bytes(b"\x00")
        report = conv.create_guidance_report(wd_file, ".wd")
        from smartlit.conversion_report import AnomalyLevel
        assert report.anomalies[0].level == AnomalyLevel.INFO

    def test_existing_formats_still_work(self):
        """Original formats should still be in SUPPORTED_FORMATS."""
        for ext in (".caj", ".nh", ".kdh", ".docx"):
            assert ext in FormatConverter.SUPPORTED_FORMATS


class TestConfigWDVIP:
    """Test config changes for WD/VIP support."""

    def test_scan_config_includes_wd_vip(self):
        from smartlit.config import ScanConfig
        cfg = ScanConfig()
        assert ".wd" in cfg.file_extensions
        assert ".vip" in cfg.file_extensions

    def test_load_config_wd_vip(self):
        from smartlit.config import load_config
        config = load_config("config.default.yaml")
        assert ".wd" in config.scan.file_extensions
        assert ".vip" in config.scan.file_extensions
