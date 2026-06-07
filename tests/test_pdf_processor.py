"""Tests for the PDF processor module."""

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from smartlit.pdf_processor import PDFProcessor, ParseResult
from smartlit.markdown_converter import ConversionResult


FIXTURE_DIR = Path(__file__).parent / "fixtures"
SAMPLE_OUTPUT_PATH = FIXTURE_DIR / "sample_mineru_output.json"


@pytest.fixture
def sample_raw():
    """Load sample MinerU output fixture."""
    with open(SAMPLE_OUTPUT_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def processor(tmp_path):
    """Create a PDFProcessor with a temp output directory."""
    return PDFProcessor(output_dir=tmp_path)


@pytest.fixture
def sample_conversion_result(sample_raw):
    """Create a ConversionResult from sample data."""
    return ConversionResult(
        markdown=sample_raw["content"],
        metadata=sample_raw["metadata"],
        images=sample_raw.get("images", []),
        tables=sample_raw.get("tables", []),
    )


class TestPDFProcessor:
    """Test suite for PDFProcessor."""

    def test_processor_stores_output(self, processor, sample_conversion_result, tmp_path):
        """Process returns ParseResult with expected content."""
        # Create a dummy file so the converter's existence check passes
        dummy = tmp_path / "dummy.pdf"
        dummy.write_bytes(b"%PDF-1.4 dummy")

        with patch.object(processor._converter, "convert", return_value=sample_conversion_result):
            result = processor.process(dummy)

        assert result is not None
        assert isinstance(result, ParseResult)
        assert "Sample Paper Title" in result.content

    def test_processor_extracts_metadata(self, processor, sample_conversion_result, tmp_path):
        """Metadata is correctly extracted from raw output."""
        dummy = tmp_path / "dummy.pdf"
        dummy.write_bytes(b"%PDF-1.4 dummy")

        with patch.object(processor._converter, "convert", return_value=sample_conversion_result):
            result = processor.process(dummy)

        assert result is not None
        assert result.metadata["pages"] == 12
        assert result.metadata["language"] == "en"

    def test_processor_handles_failure(self, processor, tmp_path):
        """Process returns None when converter raises an exception."""
        dummy = tmp_path / "bad.pdf"
        dummy.write_bytes(b"%PDF-1.4 dummy")

        with patch.object(
            processor._converter, "convert", side_effect=Exception("Conversion failed")
        ):
            result = processor.process(dummy)

        assert result is None

    def test_processor_returns_none_when_converter_returns_none(self, processor, tmp_path):
        """Process returns None when converter returns None (e.g. file not found)."""
        dummy = tmp_path / "missing.pdf"
        dummy.write_bytes(b"%PDF-1.4 dummy")

        with patch.object(processor._converter, "convert", return_value=None):
            result = processor.process(dummy)

        assert result is None

    def test_processor_backend_passthrough(self, tmp_path):
        """Processor passes backend config to MarkdownConverter."""
        proc = PDFProcessor(output_dir=tmp_path, backend="markitdown")
        assert proc._converter.backend == "markitdown"

    def test_processor_all_backends_accepted(self, tmp_path):
        """Processor accepts all valid backend names."""
        for backend in ("cloud_agent", "cloud_v4", "local_cli", "local_python", "markitdown"):
            proc = PDFProcessor(output_dir=tmp_path, backend=backend)
            assert proc._converter.backend == backend

    def test_legacy_run_mineru(self, processor, sample_conversion_result, tmp_path):
        """Legacy _run_mineru method works via converter."""
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4 dummy")

        with patch.object(processor._converter, "convert", return_value=sample_conversion_result):
            raw = processor._run_mineru(dummy)

        assert "content" in raw
        assert "Sample Paper Title" in raw["content"]
