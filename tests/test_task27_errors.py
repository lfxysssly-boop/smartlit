"""Tests for Task 27: Enhanced error handling & logging."""
import json
import logging
import pytest
from smartlit.errors import (
    SmartLitError,
    ConfigError,
    DatabaseError,
    PDFParseError,
    AIExtractionError,
    TemplateError,
    ExportError,
    ErrorReport,
    generate_error_report,
)
from smartlit.utils.logger import StructuredFormatter, set_module_level


# --- Error hierarchy tests ---

class TestErrorHierarchy:
    """Test SmartLitError and its subclasses."""

    def test_smartlit_error_is_exception(self):
        assert issubclass(SmartLitError, Exception)

    def test_subclass_inheritance(self):
        for cls in [ConfigError, DatabaseError, PDFParseError,
                    AIExtractionError, TemplateError, ExportError]:
            assert issubclass(cls, SmartLitError)

    def test_default_code_and_message(self):
        err = SmartLitError()
        assert err.code == "SMARTLIT_ERROR"
        assert "unspecified" in err.message.lower()

    def test_custom_message_and_code(self):
        err = SmartLitError(message="Custom msg", code="CUSTOM_CODE")
        assert err.message == "Custom msg"
        assert err.code == "CUSTOM_CODE"

    def test_context_preserved(self):
        err = SmartLitError(context={"file_id": "abc", "path": "/test"})
        assert err.context["file_id"] == "abc"

    def test_cause_preserved(self):
        cause = ValueError("root cause")
        err = SmartLitError(cause=cause)
        assert err.cause is cause

    def test_to_dict(self):
        err = SmartLitError(message="test", code="TEST", context={"k": "v"})
        d = err.to_dict()
        assert d["error_code"] == "TEST"
        assert d["message"] == "test"
        assert d["context"] == {"k": "v"}

    def test_subclass_defaults(self):
        assert PDFParseError().code == "PDF_PARSE_FAILED"
        assert AIExtractionError().code == "AI_EXTRACTION_FAILED"
        assert DatabaseError().code == "DATABASE_ERROR"

    def test_subclass_override(self):
        err = PDFParseError(message="Custom PDF error")
        assert err.message == "Custom PDF error"
        assert err.code == "PDF_PARSE_FAILED"


# --- Error report tests ---

class TestErrorReport:
    """Test ErrorReport generation."""

    def test_generate_from_smartlit_error(self):
        err = AIExtractionError(message="LLM timeout", context={"model": "gpt-4o"})
        report = generate_error_report(err, module="ai_engine")
        assert report.error_code == "AI_EXTRACTION_FAILED"
        assert report.message == "LLM timeout"
        assert report.module == "ai_engine"

    def test_generate_from_generic_exception(self):
        err = ValueError("bad value")
        report = generate_error_report(err, module="test")
        assert report.error_code == "ValueError"

    def test_input_summary_preserved(self):
        report = generate_error_report(
            Exception("test"),
            input_summary={"content_length": 5000, "title": "Paper X"},
        )
        assert report.input_summary["content_length"] == 5000

    def test_report_to_dict(self):
        report = generate_error_report(Exception("test"), module="m")
        d = report.to_dict()
        assert "timestamp" in d
        assert "error_code" in d
        assert "traceback" in d

    def test_report_format_text(self):
        report = generate_error_report(
            SmartLitError(message="err", code="ERR", context={"k": "v"}),
            module="test_mod",
        )
        text = report.format_text()
        assert "SmartLit Error Report" in text
        assert "ERR" in text
        assert "test_mod" in text

    def test_traceback_captured(self):
        try:
            raise RuntimeError("boom")
        except RuntimeError:
            report = generate_error_report(RuntimeError("boom"), module="test")
            assert "RuntimeError" in report.traceback_str


# --- Structured logging tests ---

class TestStructuredLogging:
    """Test structured JSON formatter and per-module levels."""

    def test_structured_formatter_produces_json(self):
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="Test message", args=(), exc_info=None,
        )
        output = formatter.format(record)
        data = json.loads(output)
        assert data["message"] == "Test message"
        assert data["level"] == "INFO"
        assert data["logger"] == "test"

    def test_structured_formatter_includes_exception(self):
        formatter = StructuredFormatter()
        try:
            raise ValueError("bad")
        except ValueError:
            import sys
            exc_info = sys.exc_info()
        record = logging.LogRecord(
            name="test", level=logging.ERROR, pathname="", lineno=0,
            msg="Error occurred", args=(), exc_info=exc_info,
        )
        output = formatter.format(record)
        data = json.loads(output)
        assert "exception" in data
        assert data["exception"]["type"] == "ValueError"

    def test_structured_formatter_extra_fields(self):
        formatter = StructuredFormatter()
        record = logging.LogRecord(
            name="test", level=logging.WARNING, pathname="", lineno=0,
            msg="Warning", args=(), exc_info=None,
        )
        record.file_id = "abc123"
        record.module = "pipeline"
        output = formatter.format(record)
        data = json.loads(output)
        assert data["file_id"] == "abc123"
        assert data["module"] == "pipeline"

    def test_set_module_level(self):
        set_module_level("smartlit.test_module", "DEBUG")
        logger = logging.getLogger("smartlit.test_module")
        assert logger.level == logging.DEBUG

    def test_set_module_level_int(self):
        set_module_level("smartlit.test_int", logging.WARNING)
        logger = logging.getLogger("smartlit.test_int")
        assert logger.level == logging.WARNING
