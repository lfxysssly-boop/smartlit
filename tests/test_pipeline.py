"""Tests for the Pipeline orchestrator."""
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.pipeline import Pipeline
from smartlit.models import ProcessingStatus
from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding

SAMPLE_KNOWLEDGE = ExtractedKnowledge(
    title="Test Paper",
    authors=["Author A"],
    year=2024,
    abstract_zh="测试摘要",
    key_findings=[KeyFinding(statement="发现1", evidence="证据1", citations=[1])],
    methodology="测试方法",
    limitations=[],
    keywords=["test"],
)


@pytest.fixture
def pipeline_env(tmp_path):
    scan_dir = tmp_path / "papers"
    scan_dir.mkdir()
    (scan_dir / "test.pdf").touch()
    vault_dir = tmp_path / "vault"
    return {
        "scan_dir": str(scan_dir),
        "vault_path": str(vault_dir),
        "db_path": str(tmp_path / "test.db"),
        "output_dir": str(tmp_path / "parsed"),
    }


def test_pipeline_end_to_end(pipeline_env):
    pipe = Pipeline(**pipeline_env)
    with patch.object(pipe.pdf_processor, "process") as mock_parse, \
         patch.object(pipe.ai_engine, "extract", return_value=SAMPLE_KNOWLEDGE):
        mock_parse.return_value = MagicMock(
            content="Test content", metadata={"pages": 1}, raw_path=Path("/tmp/test.json"),
        )
        stats = pipe.run()
    assert stats["scanned"] >= 1
    assert stats["processed"] >= 1
    assert stats["failed"] == 0


def test_pipeline_handles_parse_failure(pipeline_env):
    pipe = Pipeline(**pipeline_env)
    with patch.object(pipe.pdf_processor, "process", return_value=None):
        stats = pipe.run()
    assert stats["failed"] >= 1
