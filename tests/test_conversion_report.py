"""Tests for the conversion_report module (Phase 2.1 T1.4)."""

import json
from pathlib import Path

import pytest

from smartlit.conversion_report import (
    Anomaly,
    AnomalyLevel,
    ConversionReport,
    ConversionReportManager,
    ConversionStatus,
)


class TestAnomaly:
    """Test Anomaly dataclass."""

    def test_creation(self):
        a = Anomaly(level=AnomalyLevel.WARNING, stage="validation", message="test")
        assert a.level == AnomalyLevel.WARNING
        assert a.stage == "validation"

    def test_to_dict(self):
        a = Anomaly(level=AnomalyLevel.ERROR, stage="cleaning", message="fail", details={"k": "v"})
        d = a.to_dict()
        assert d["level"] == "error"
        assert d["details"] == {"k": "v"}


class TestConversionReport:
    """Test ConversionReport dataclass."""

    def test_defaults(self):
        r = ConversionReport()
        assert r.conversion_status == ConversionStatus.SKIPPED
        assert r.validation_passed is False
        assert r.anomalies == []

    def test_add_anomaly(self):
        r = ConversionReport()
        r.add_anomaly(AnomalyLevel.WARNING, "test", "msg")
        assert len(r.anomalies) == 1
        assert r.anomalies[0].level == AnomalyLevel.WARNING

    def test_has_critical(self):
        r = ConversionReport()
        assert r.has_critical() is False
        r.add_anomaly(AnomalyLevel.CRITICAL, "test", "critical")
        assert r.has_critical() is True

    def test_has_errors(self):
        r = ConversionReport()
        r.add_anomaly(AnomalyLevel.ERROR, "test", "err")
        assert r.has_errors() is True

    def test_anomaly_summary(self):
        r = ConversionReport()
        r.add_anomaly(AnomalyLevel.WARNING, "test", "w1")
        r.add_anomaly(AnomalyLevel.WARNING, "test", "w2")
        r.add_anomaly(AnomalyLevel.ERROR, "test", "e1")
        summary = r.anomaly_summary()
        assert summary["warning"] == 2
        assert summary["error"] == 1

    def test_finalize(self):
        r = ConversionReport()
        assert r.completed_at == ""
        r.finalize()
        assert r.completed_at != ""

    def test_to_dict_structure(self):
        r = ConversionReport(file_id="test123", original_format=".pdf")
        d = r.to_dict()
        assert d["file_id"] == "test123"
        assert "conversion" in d
        assert "validation" in d
        assert "cleaning" in d
        assert "final" in d
        assert "anomalies" in d
        assert "anomaly_summary" in d

    def test_format_text(self):
        r = ConversionReport(file_id="test", original_path="/path/to/file.pdf")
        text = r.format_text()
        assert "SmartLit Conversion Report" in text
        assert "test" in text


class TestConversionReportManager:
    """Test ConversionReportManager."""

    def test_create_report(self, tmp_path):
        mgr = ConversionReportManager(output_dir=str(tmp_path / "reports"))
        r = mgr.create_report("id1", "/path/file.pdf", ".pdf")
        assert r.file_id == "id1"
        assert len(mgr.get_reports()) == 1

    def test_save_report(self, tmp_path):
        mgr = ConversionReportManager(output_dir=str(tmp_path / "reports"))
        r = mgr.create_report("id1", "/path/file.pdf", ".pdf")
        r.conversion_status = ConversionStatus.SUCCESS
        path = mgr.save_report(r)
        assert path.exists()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["file_id"] == "id1"

    def test_save_summary_empty(self, tmp_path):
        mgr = ConversionReportManager(output_dir=str(tmp_path / "reports"))
        path = mgr.save_summary()
        assert path.exists()
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["total"] == 0

    def test_save_summary_with_reports(self, tmp_path):
        mgr = ConversionReportManager(output_dir=str(tmp_path / "reports"))
        r1 = mgr.create_report("id1", "/f1.pdf", ".pdf")
        r1.conversion_status = ConversionStatus.SUCCESS
        r2 = mgr.create_report("id2", "/f2.pdf", ".pdf")
        r2.conversion_status = ConversionStatus.FAILED
        r2.add_anomaly(AnomalyLevel.ERROR, "test", "fail")

        summary = mgr.generate_summary()
        assert summary["total"] == 2
        assert summary["status_counts"]["success"] == 1
        assert summary["status_counts"]["failed"] == 1

    def test_clear(self, tmp_path):
        mgr = ConversionReportManager(output_dir=str(tmp_path / "reports"))
        mgr.create_report("id1", "/f1.pdf", ".pdf")
        assert len(mgr.get_reports()) == 1
        mgr.clear()
        assert len(mgr.get_reports()) == 0
