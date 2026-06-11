"""Structured conversion report for SmartLit (Phase 2.1 T1.4).

Generates detailed reports for each file processed through the pipeline,
including conversion results, validation outcomes, cleaning actions,
and anomaly tracking.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.conversion_report")


class ConversionStatus(str, Enum):
    """Status of a conversion attempt."""

    SUCCESS = "success"
    FAILED = "failed"
    DEGRADED = "degraded"  # Used a fallback tier
    PASSWORD_PROTECTED = "password_protected"
    NEEDS_MANUAL = "needs_manual"
    SKIPPED = "skipped"


class AnomalyLevel(str, Enum):
    """Severity level for anomalies."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class Anomaly:
    """A single anomaly detected during processing."""

    level: AnomalyLevel
    stage: str  # e.g. "conversion", "validation", "cleaning"
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "level": self.level.value,
            "stage": self.stage,
            "message": self.message,
            "details": self.details,
        }


@dataclass
class ConversionReport:
    """Structured report for a single file processed through the pipeline.

    Tracks every stage: conversion, validation, cleaning, and final outcome.
    """

    file_id: str = ""
    original_path: str = ""
    original_format: str = ""
    format_native: bool = True  # False for .wd/.vip (non-native parse)
    original_size_bytes: int = 0

    # Conversion stage
    conversion_status: ConversionStatus = ConversionStatus.SKIPPED
    conversion_tier: int = 0  # 1=native, 2=libreoffice, 3=stub
    converted_path: str = ""
    converted_size_bytes: int = 0
    conversion_duration_ms: int = 0

    # Validation stage
    validation_passed: bool = False
    validation_page_check: bool = False
    validation_size_check: bool = False
    validation_text_check: bool = False
    validation_details: dict[str, Any] = field(default_factory=dict)

    # Cleaning stage
    cleaning_performed: bool = False
    password_removed: bool = False
    rotation_corrected: bool = False
    borders_cropped: bool = False
    blank_pages_removed: int = 0
    metadata_cleaned: bool = False
    cleaning_warnings: list[str] = field(default_factory=list)

    # Final outcome
    final_path: str = ""
    final_size_bytes: int = 0
    final_page_count: int = 0
    processing_duration_ms: int = 0

    # Anomalies
    anomalies: list[Anomaly] = field(default_factory=list)

    # Phase 1: Quality assessment
    quality: dict[str, Any] = field(default_factory=dict)

    # Phase 1: AI call tracking
    ai_calls: list[dict[str, Any]] = field(default_factory=list)

    # Phase 1: Resource usage
    resource_usage: dict[str, Any] = field(default_factory=dict)

    # Phase 1: Stage timeline
    stage_timeline: list[dict[str, Any]] = field(default_factory=list)

    # Timestamps
    started_at: str = field(default_factory=lambda: datetime.now().isoformat())
    completed_at: str = ""

    def record_stage_start(self, stage_name: str) -> None:
        """Record the start of a pipeline stage."""
        self.stage_timeline.append({
            "stage": stage_name,
            "start_time": datetime.now().isoformat(),
            "end_time": None,
            "duration_seconds": 0.0,
        })

    def record_stage_end(self, stage_name: str) -> None:
        """Record the end of a pipeline stage."""
        for stage in reversed(self.stage_timeline):
            if stage["stage"] == stage_name and stage["end_time"] is None:
                stage["end_time"] = datetime.now().isoformat()
                start = datetime.fromisoformat(stage["start_time"])
                end = datetime.fromisoformat(stage["end_time"])
                stage["duration_seconds"] = round((end - start).total_seconds(), 3)
                break

    def record_ai_call(self, model: str, tokens: int = 0, cache_hit: bool = False, cost_estimate: float = 0.0) -> None:
        """Record an AI model call."""
        self.ai_calls.append({
            "model": model,
            "tokens": tokens,
            "cache_hit": cache_hit,
            "cost_estimate": cost_estimate,
            "timestamp": datetime.now().isoformat(),
        })

    def record_resource_usage(self) -> None:
        """Record current resource usage.

        Priority: psutil (cross-platform) > resource (Unix) > fallback (0).
        """
        # 1. psutil (cross-platform, preferred)
        try:
            import psutil
            proc = psutil.Process()
            mem_info = proc.memory_info()
            cpu_times = proc.cpu_times()
            self.resource_usage = {
                "peak_memory_kb": round(mem_info.rss / 1024),
                "cpu_user_time_sec": round(cpu_times.user, 3),
            }
            return
        except Exception as exc:
            logger.warning("Conversion report step failed: %s", exc, exc_info=True)

        # 2. resource module (Unix only)
        try:
            import resource  # type: ignore[import-not-found]
            usage = resource.getrusage(resource.RUSAGE_SELF)
            self.resource_usage = {
                "peak_memory_kb": usage.ru_maxrss,
                "cpu_user_time_sec": round(usage.ru_utime, 3),
            }
            return
        except (ImportError, AttributeError):
            pass

        # 3. Fallback
        self.resource_usage = {"peak_memory_kb": 0, "cpu_user_time_sec": 0}

    def add_anomaly(
        self,
        level: AnomalyLevel,
        stage: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Add an anomaly to this report."""
        self.anomalies.append(
            Anomaly(level=level, stage=stage, message=message, details=details or {})
        )

    def has_critical(self) -> bool:
        """Return True if any critical anomalies exist."""
        return any(a.level == AnomalyLevel.CRITICAL for a in self.anomalies)

    def has_errors(self) -> bool:
        """Return True if any error-level anomalies exist."""
        return any(
            a.level in (AnomalyLevel.ERROR, AnomalyLevel.CRITICAL)
            for a in self.anomalies
        )

    def anomaly_summary(self) -> dict[str, int]:
        """Return a count of anomalies by level."""
        summary: dict[str, int] = {}
        for a in self.anomalies:
            summary[a.level.value] = summary.get(a.level.value, 0) + 1
        return summary

    def finalize(self) -> None:
        """Mark the report as completed and set the timestamp."""
        self.completed_at = datetime.now().isoformat()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the full report to a dict."""
        return {
            "file_id": self.file_id,
            "original_path": self.original_path,
            "original_format": self.original_format,
            "format_native": self.format_native,
            "original_size_bytes": self.original_size_bytes,
            "conversion": {
                "status": self.conversion_status.value,
                "tier": self.conversion_tier,
                "converted_path": self.converted_path,
                "converted_size_bytes": self.converted_size_bytes,
                "duration_ms": self.conversion_duration_ms,
            },
            "validation": {
                "passed": self.validation_passed,
                "page_check": self.validation_page_check,
                "size_check": self.validation_size_check,
                "text_check": self.validation_text_check,
                "details": self.validation_details,
            },
            "cleaning": {
                "performed": self.cleaning_performed,
                "password_removed": self.password_removed,
                "rotation_corrected": self.rotation_corrected,
                "borders_cropped": self.borders_cropped,
                "blank_pages_removed": self.blank_pages_removed,
                "metadata_cleaned": self.metadata_cleaned,
                "warnings": self.cleaning_warnings,
            },
            "final": {
                "path": self.final_path,
                "size_bytes": self.final_size_bytes,
                "page_count": self.final_page_count,
                "processing_duration_ms": self.processing_duration_ms,
            },
            "anomalies": [a.to_dict() for a in self.anomalies],
            "quality": self.quality,
            "ai_calls": self.ai_calls,
            "resource_usage": self.resource_usage,
            "stage_timeline": self.stage_timeline,
            "anomaly_summary": self.anomaly_summary(),
            "started_at": self.started_at,
            "completed_at": self.completed_at,
        }

    def format_text(self) -> str:
        """Format as human-readable text report."""
        lines = [
            "=== SmartLit Conversion Report ===",
            "File: %s" % self.original_path,
            "Format: %s" % self.original_format,
            "Native parse: %s" % ("Yes" if self.format_native else "No - consider exporting to RIS/BibTeX"),
            "ID: %s" % self.file_id,
            "",
            "--- Conversion ---",
            "Status: %s" % self.conversion_status.value,
            "Tier: %d" % self.conversion_tier,
            "Output: %s" % self.converted_path,
            "Duration: %dms" % self.conversion_duration_ms,
            "",
            "--- Validation ---",
            "Passed: %s" % self.validation_passed,
            "  Page check: %s" % self.validation_page_check,
            "  Size check: %s" % self.validation_size_check,
            "  Text check: %s" % self.validation_text_check,
        ]

        if self.cleaning_performed:
            lines.extend([
                "",
                "--- Cleaning ---",
                "Password removed: %s" % self.password_removed,
                "Rotation corrected: %s" % self.rotation_corrected,
                "Borders cropped: %s" % self.borders_cropped,
                "Blank pages removed: %d" % self.blank_pages_removed,
                "Metadata cleaned: %s" % self.metadata_cleaned,
            ])

        if self.anomalies:
            lines.extend(["", "--- Anomalies (%d) ---" % len(self.anomalies)])
            for a in self.anomalies:
                lines.append("  [%s] %s: %s" % (a.level.value, a.stage, a.message))

        lines.extend([
            "",
            "--- Final ---",
            "Output: %s" % self.final_path,
            "Size: %d bytes" % self.final_size_bytes,
            "Pages: %d" % self.final_page_count,
            "Total duration: %dms" % self.processing_duration_ms,
            "",
            "Started: %s" % self.started_at,
            "Completed: %s" % self.completed_at,
        ])

        return "\n".join(lines)


class ConversionReportManager:
    """Manages conversion reports: creation, storage, and summary generation."""

    def __init__(self, output_dir: str = "conversion_reports") -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._reports: list[ConversionReport] = []

    def create_report(
        self,
        file_id: str,
        original_path: str,
        original_format: str,
    ) -> ConversionReport:
        """Create and register a new report."""
        report = ConversionReport(
            file_id=file_id,
            original_path=original_path,
            original_format=original_format,
        )
        try:
            report.original_size_bytes = Path(original_path).stat().st_size
        except Exception as exc:
            logger.warning("Conversion report step failed: %s", exc, exc_info=True)
        self._reports.append(report)
        return report

    def save_report(self, report: ConversionReport) -> Path:
        """Save a single report as JSON."""
        report.finalize()
        filename = "%s_report.json" % report.file_id.replace("/", "_").replace("\\", "_")
        output_path = self.output_dir / filename

        try:
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(report.to_dict(), f, indent=2, ensure_ascii=False, default=str)
            logger.info("Conversion report saved: %s", output_path)
        except Exception:
            logger.exception("Failed to save conversion report: %s", output_path)

        return output_path

    def save_summary(self) -> Path:
        """Save a summary of all reports."""
        summary = self.generate_summary()
        output_path = self.output_dir / "summary.json"

        try:
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2, ensure_ascii=False, default=str)
            logger.info("Conversion summary saved: %s", output_path)
        except Exception:
            logger.exception("Failed to save conversion summary")

        return output_path

    def generate_summary(self) -> dict[str, Any]:
        """Generate aggregate statistics from all reports."""
        total = len(self._reports)
        if total == 0:
            return {"total": 0}

        status_counts: dict[str, int] = {}
        anomaly_counts: dict[str, int] = {}
        total_anomalies = 0
        critical_files: list[str] = []
        error_files: list[str] = []

        for report in self._reports:
            status = report.conversion_status.value
            status_counts[status] = status_counts.get(status, 0) + 1

            for anomaly in report.anomalies:
                level = anomaly.level.value
                anomaly_counts[level] = anomaly_counts.get(level, 0) + 1
                total_anomalies += 1

            if report.has_critical():
                critical_files.append(report.file_id)
            elif report.has_errors():
                error_files.append(report.file_id)

        return {
            "total": total,
            "status_counts": status_counts,
            "anomaly_counts": anomaly_counts,
            "total_anomalies": total_anomalies,
            "critical_files": critical_files,
            "error_files": error_files,
            "success_rate": round(
                status_counts.get("success", 0) / total * 100, 1
            ),
        }

    def get_reports(self) -> list[ConversionReport]:
        """Return all registered reports."""
        return list(self._reports)

    def clear(self) -> None:
        """Clear all registered reports."""
        self._reports.clear()
