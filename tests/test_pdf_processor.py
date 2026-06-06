"""Tests for the PDF processor module."""

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from smartlit.pdf_processor import PDFProcessor, ParseResult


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


class TestPDFProcessor:
    """Test suite for PDFProcessor."""

    def test_processor_stores_output(self, processor, sample_raw):
        """Process returns ParseResult with expected content."""
        with patch.object(processor, "_run_mineru", return_value=sample_raw):
            result = processor.process(Path("dummy.pdf"))

        assert result is not None
        assert isinstance(result, ParseResult)
        assert "Sample Paper Title" in result.content

    def test_processor_extracts_metadata(self, processor, sample_raw):
        """Metadata is correctly extracted from raw output."""
        with patch.object(processor, "_run_mineru", return_value=sample_raw):
            result = processor.process(Path("dummy.pdf"))

        assert result is not None
        assert result.metadata["pages"] == 12
        assert result.metadata["language"] == "en"

    def test_processor_handles_failure(self, processor):
        """Process returns None when MinerU raises an exception."""
        with patch.object(
            processor, "_run_mineru", side_effect=Exception("MinerU failed")
        ):
            result = processor.process(Path("bad.pdf"))

        assert result is None