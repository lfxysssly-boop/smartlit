"""Tests for P1.1: psutil-based resource usage recording."""
from __future__ import annotations

from smartlit.conversion_report import ConversionReport


class TestResourceUsagePsutil:
    """Verify record_resource_usage uses psutil on Windows."""

    def test_returns_real_data_on_windows(self) -> None:
        """record_resource_usage should return non-zero values via psutil."""
        report = ConversionReport()
        report.record_resource_usage()
        assert report.resource_usage["peak_memory_kb"] > 0, (
            "Expected positive peak_memory_kb from psutil"
        )
        assert report.resource_usage["cpu_user_time_sec"] >= 0, (
            "Expected non-negative cpu_user_time_sec from psutil"
        )

    def test_fields_are_numeric(self) -> None:
        """Resource usage fields should be int/float."""
        report = ConversionReport()
        report.record_resource_usage()
        assert isinstance(report.resource_usage["peak_memory_kb"], (int, float))
        assert isinstance(report.resource_usage["cpu_user_time_sec"], (int, float))

    def test_resource_usage_in_to_dict(self) -> None:
        """resource_usage should appear in serialized report."""
        report = ConversionReport()
        report.record_resource_usage()
        d = report.to_dict()
        assert "resource_usage" in d
        assert d["resource_usage"]["peak_memory_kb"] > 0

    def test_called_multiple_times_updates(self) -> None:
        """Multiple calls should update resource usage."""
        report = ConversionReport()
        report.record_resource_usage()
        first = report.resource_usage["peak_memory_kb"]
        report.record_resource_usage()
        second = report.resource_usage["peak_memory_kb"]
        assert second >= first

    def test_psutil_import_available(self) -> None:
        """psutil should be importable in the test environment."""
        import psutil
        proc = psutil.Process()
        assert proc.pid > 0