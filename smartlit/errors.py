"""Unified error handling for SmartLit (Task 27 + Phase 2.1).

Defines SmartLitError base class and domain-specific subclasses,
plus error report generation for diagnostics.
"""
from __future__ import annotations

import logging
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


class SmartLitError(Exception):
    """Base exception for all SmartLit errors."""

    code: str = "SMARTLIT_ERROR"
    message: str = "An unspecified SmartLit error occurred."

    def __init__(
        self,
        message: str | None = None,
        code: str | None = None,
        context: dict[str, Any] | None = None,
        cause: Exception | None = None,
    ) -> None:
        self.message = message or self.__class__.message
        self.code = code or self.__class__.code
        self.context = context or {}
        self.cause = cause
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_code": self.code,
            "message": self.message,
            "context": self.context,
            "cause": str(self.cause) if self.cause else None,
        }


# --- Domain-specific error subclasses ---

class ConfigError(SmartLitError):
    """Configuration loading or validation error."""
    code = "CONFIG_ERROR"
    message = "Configuration error."


class DatabaseError(SmartLitError):
    """Database operation error."""
    code = "DATABASE_ERROR"
    message = "Database operation failed."


class PDFParseError(SmartLitError):
    """PDF parsing or processing error."""
    code = "PDF_PARSE_FAILED"
    message = "PDF parsing failed."


class AIExtractionError(SmartLitError):
    """AI extraction error (LLM call, response parsing)."""
    code = "AI_EXTRACTION_FAILED"
    message = "AI knowledge extraction failed."


class TemplateError(SmartLitError):
    """Prompt template loading or rendering error."""
    code = "TEMPLATE_ERROR"
    message = "Prompt template error."


class ExportError(SmartLitError):
    """Export operation error."""
    code = "EXPORT_ERROR"
    message = "Export operation failed."


class FileWatcherError(SmartLitError):
    """File watcher error."""
    code = "FILE_WATCHER_ERROR"
    message = "File watcher error."


class APIError(SmartLitError):
    """Web API error."""
    code = "API_ERROR"
    message = "API error."


# --- Phase 2.1: New error subclasses ---

class ValidationError(SmartLitError):
    """Post-conversion quality validation error."""
    code = "VALIDATION_FAILED"
    message = "Quality validation failed after conversion."


class CleaningError(SmartLitError):
    """PDF cleaning error."""
    code = "CLEANING_FAILED"
    message = "PDF cleaning failed."


class PasswordError(SmartLitError):
    """PDF password removal error."""
    code = "PASSWORD_PROTECTED"
    message = "PDF is password protected and cannot be unlocked."


class ConversionError(SmartLitError):
    """Format conversion error (all tiers failed)."""
    code = "CONVERSION_FAILED"
    message = "All conversion tiers failed."


# --- Error report ---

@dataclass
class ErrorReport:
    """Detailed error report for diagnostics."""

    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    error_code: str = ""
    message: str = ""
    module: str = ""
    context: dict[str, Any] = field(default_factory=dict)
    traceback_str: str = ""
    input_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "error_code": self.error_code,
            "message": self.message,
            "module": self.module,
            "context": self.context,
            "traceback": self.traceback_str,
            "input_summary": self.input_summary,
        }

    def format_text(self) -> str:
        """Format as human-readable text."""
        lines = [
            "=== SmartLit Error Report ===",
            "Time: %s" % self.timestamp,
            "Error Code: %s" % self.error_code,
            "Module: %s" % self.module,
            "Message: %s" % self.message,
        ]
        if self.context:
            lines.append("Context:")
            for k, v in self.context.items():
                lines.append("  %s: %s" % (k, v))
        if self.input_summary:
            lines.append("Input Summary:")
            for k, v in self.input_summary.items():
                lines.append("  %s: %s" % (k, v))
        if self.traceback_str:
            lines.append("Traceback:")
            lines.append(self.traceback_str)
        return "\n".join(lines)


def generate_error_report(
    exc: Exception,
    module: str = "",
    context: dict[str, Any] | None = None,
    input_summary: dict[str, Any] | None = None,
) -> ErrorReport:
    """Generate an ErrorReport from an exception."""
    code = exc.code if isinstance(exc, SmartLitError) else type(exc).__name__
    return ErrorReport(
        error_code=code,
        message=str(exc),
        module=module,
        context=context if context else (exc.context if isinstance(exc, SmartLitError) else {}),
        traceback_str=traceback.format_exc(),
        input_summary=input_summary or {},
    )
