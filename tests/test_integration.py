"""Integration tests for SmartLit (Task 30).

End-to-end tests that exercise the full pipeline with mocked external APIs,
performance baselines, and stress tests.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from smartlit.config import SmartLitConfig
from smartlit.db import Database
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.pdf_processor import ParseResult
from smartlit.language_detector import DetectionResult
from smartlit.classifier import ClassificationResult
from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def integration_config(tmp_path):
    """Config pointing to temp directories with max_concurrent=1."""
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "integration.db")
    cfg.scan.scan_dir = str(tmp_path / "papers")
    cfg.obsidian.vault_path = str(tmp_path / "vault")
    cfg.ai.default_granularity = "full_text"
    cfg.ai.max_concurrent = 1  # sequential for test stability
    # Create scan dir with a fake PDF
    papers_dir = tmp_path / "papers"
    papers_dir.mkdir(parents=True, exist_ok=True)
    (papers_dir / "sample.pdf").write_bytes(b"%PDF-1.4 fake pdf content")
    (papers_dir / "sample2.pdf").write_bytes(b"%PDF-1.4 another fake pdf")
    # Vault dir
    (tmp_path / "vault").mkdir(parents=True, exist_ok=True)
    return cfg


def _write_text_pdf(path: Path, label: str) -> None:
    """Exercise real PDF preprocessing without broken files or network providers."""
    import pymupdf

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 90), "Synthetic literature fixture: " + label)
        page.insert_text((72, 114), "Test of batch processing and storage consistency.")
        doc.save(path)


def _replace_placeholder_pdfs(papers: Path) -> None:
    for source in papers.glob("*.pdf"):
        source.unlink()
        _write_text_pdf(source, source.stem)


def _make_knowledge(title="Test Paper", year=2024):
    """Create a sample ExtractedKnowledge for mocking."""
    return ExtractedKnowledge(
        title=title,
        authors=["Author A", "Author B"],
        year=year,
        doi="10.1234/test.2024",
        abstract_zh="This is a test abstract about testing.",
        key_findings=[
            KeyFinding(statement="Finding 1", evidence="Evidence 1", citations=[1]),
            KeyFinding(statement="Finding 2", evidence="Evidence 2", citations=[2, 3]),
        ],
        methodology="Experimental study with control group",
        limitations=["Small sample size"],
        keywords=["testing", "integration", "academic"],
        relevance_score=0.85,
    )


def _make_parse_result(content="Parsed PDF content for testing."):
    """Create a sample ParseResult for mocking."""
    return ParseResult(
        content=content,
        metadata={"pages": 5, "format": "pdf"},
        images=[],
        tables=[],
        raw_path=Path("/tmp/parsed.md"),
    )


# ---------------------------------------------------------------------------
# Test: End-to-End Pipeline
# ---------------------------------------------------------------------------

class TestEndToEndPipeline:
    """Full pipeline: config -> scan -> dedup -> parse -> extract -> save -> DB."""

    def test_full_pipeline_single_file(self, integration_config, tmp_path):
        """Process one PDF through the full pipeline and verify DB state."""
        from smartlit.pipeline import Pipeline

        # Remove sample2 so only one file is processed
        (tmp_path / "papers" / "sample2.pdf").unlink()

        pipe = Pipeline(config=integration_config)

        mock_parse = _make_parse_result()
        mock_knowledge = _make_knowledge()
        mock_note_path = tmp_path / "vault" / "Test Paper.md"

        with patch.object(pipe.pdf_processor, "process", return_value=mock_parse) as pp, \
             patch.object(pipe.ai_engine, "extract", return_value=mock_knowledge) as ae, \
             patch.object(pipe.obsidian_writer, "write", return_value=mock_note_path) as ow:
            stats = pipe.run()

        assert stats["scanned"] == 1
        assert stats["new_files"] == 1
        assert stats["processed"] == 1
        assert stats["failed"] == 0
        assert stats["notes_generated"] == 1

        # Verify DB record
        records = pipe.db.get_all_records()
        assert len(records) == 1
        rec = records[0]
        assert rec.status == ProcessingStatus.COMPLETED
        assert rec.title == "Test Paper"
        assert rec.year == 2024
        assert rec.doi == "10.1234/test.2024"

        # Verify mocks were called
        pp.assert_called_once()
        ae.assert_called_once()
        ow.assert_called_once()

    def test_full_pipeline_multiple_files(self, integration_config):
        """Process multiple PDFs and verify all are handled."""
        from smartlit.pipeline import Pipeline

        pipe = Pipeline(config=integration_config)
        knowledge_map = {
            "sample.pdf": _make_knowledge("Paper One", 2023),
            "sample2.pdf": _make_knowledge("Paper Two", 2024),
        }
        call_count = {"parse": 0, "extract": 0, "save": 0}

        def mock_parse(path, **kwargs):
            call_count["parse"] += 1
            return _make_parse_result(f"Content of {Path(path).name}")

        def mock_extract(**kwargs):
            call_count["extract"] += 1
            fp = kwargs.get("file_path", "")
            for key, val in knowledge_map.items():
                if key in str(fp):
                    return val
            return _make_knowledge()

        def mock_write(knowledge, original_path, **kwargs):
            call_count["save"] += 1
            return Path(f"/vault/{knowledge.title}.md")

        with patch.object(pipe.pdf_processor, "process", side_effect=mock_parse), \
             patch.object(pipe.ai_engine, "extract", side_effect=mock_extract), \
             patch.object(pipe.obsidian_writer, "write", side_effect=mock_write):
            stats = pipe.run()

        assert stats["scanned"] == 2
        assert stats["new_files"] == 2
        assert stats["processed"] == 2
        assert call_count["parse"] == 2
        assert call_count["extract"] == 2
        assert call_count["save"] == 2

    def test_pipeline_dedup_skips_existing(self, integration_config, tmp_path):
        """Running the pipeline twice should skip duplicates."""
        from smartlit.pipeline import Pipeline

        (tmp_path / "papers" / "sample2.pdf").unlink()
        pipe = Pipeline(config=integration_config)

        mock_parse = _make_parse_result()
        mock_knowledge = _make_knowledge()
        mock_note_path = tmp_path / "vault" / "Test Paper.md"

        with patch.object(pipe.pdf_processor, "process", return_value=mock_parse), \
             patch.object(pipe.ai_engine, "extract", return_value=mock_knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=mock_note_path):
            stats1 = pipe.run()
            assert stats1["new_files"] == 1

            # Second run — should skip
            stats2 = pipe.run()
            assert stats2["skipped_duplicates"] == 1
            assert stats2["new_files"] == 0

    def test_pipeline_handles_parse_failure(self, integration_config, tmp_path):
        """PDF parse failure should mark record as FAILED."""
        from smartlit.pipeline import Pipeline

        (tmp_path / "papers" / "sample2.pdf").unlink()
        pipe = Pipeline(config=integration_config)

        with patch.object(pipe.pdf_processor, "process", return_value=None):
            stats = pipe.run()

        assert stats["failed"] == 1
        assert stats["processed"] == 0

        records = pipe.db.get_all_records()
        assert len(records) == 1
        assert records[0].status == ProcessingStatus.FAILED

    def test_pipeline_handles_ai_extraction_failure(self, integration_config, tmp_path):
        """AI extraction failure should mark record as FAILED."""
        from smartlit.pipeline import Pipeline

        (tmp_path / "papers" / "sample2.pdf").unlink()
        pipe = Pipeline(config=integration_config)

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=None):
            stats = pipe.run()

        assert stats["failed"] == 1
        assert stats["processed"] == 0

    def test_pipeline_resume_mode(self, integration_config, tmp_path):
        """Resume mode should re-process pending records."""
        from smartlit.pipeline import Pipeline

        (tmp_path / "papers" / "sample2.pdf").unlink()
        pipe = Pipeline(config=integration_config)

        # Manually insert a pending record
        rec = LiteratureRecord(
            file_id="resume-test-001",
            original_path=tmp_path / "papers" / "sample.pdf",
            file_hash="fakehash",
            status=ProcessingStatus.PENDING,
        )
        pipe.db.upsert_record(rec)

        mock_knowledge = _make_knowledge()
        mock_note_path = tmp_path / "vault" / "Test Paper.md"

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=mock_knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=mock_note_path):
            stats = pipe.run(resume=True)

        assert stats["processed"] == 1


# ---------------------------------------------------------------------------
# Test: Quality Assessment Integration
# ---------------------------------------------------------------------------

class TestQualityIntegration:
    """Integration test for quality scoring after extraction."""

    def test_quality_scores_good_extraction(self):
        """A well-filled extraction should score high."""
        pytest.importorskip("jinja2")
        from smartlit.quality import QualityAssessor

        assessor = QualityAssessor()
        knowledge = _make_knowledge()
        report = assessor.assess(knowledge)

        assert report.score >= 60
        assert not report.needs_review or report.score >= 50

    def test_quality_scores_poor_extraction(self):
        """A nearly empty extraction should score low and flag for review."""
        pytest.importorskip("jinja2")
        from smartlit.quality import QualityAssessor

        assessor = QualityAssessor()
        poor = ExtractedKnowledge(
            title="X",
            abstract_zh="",
            key_findings=[],
            methodology="",
            relevance_score=0.0,
        )
        report = assessor.assess(poor)

        assert report.score < 50
        assert report.needs_review
        assert len(report.issues) > 0


# ---------------------------------------------------------------------------
# Test: Error Handling Integration
# ---------------------------------------------------------------------------

class TestErrorHandlingIntegration:
    """Integration test for error hierarchy and reporting."""

    def test_error_report_captures_context(self):
        """ErrorReport should capture full context for diagnostics."""
        from smartlit.errors import PDFParseError, generate_error_report

        try:
            raise PDFParseError(
                message="Corrupted PDF structure",
                context={"file_path": "/test.pdf", "pages": 0},
            )
        except PDFParseError as e:
            report = generate_error_report(e)

        assert report.error_code == "PDF_PARSE_FAILED"
        assert "Corrupted PDF" in report.message
        assert report.context["file_path"] == "/test.pdf"

    def test_error_chaining_preserves_cause(self):
        """Chained errors should preserve the original cause."""
        from smartlit.errors import AIExtractionError, SmartLitError

        original = ValueError("API timeout")
        try:
            raise AIExtractionError(
                message="LLM extraction failed",
                cause=original,
            )
        except AIExtractionError as e:
            assert e.cause is original
            assert "timeout" in str(e.cause)


# ---------------------------------------------------------------------------
# Test: Config Integration
# ---------------------------------------------------------------------------

class TestConfigIntegration:
    """Integration test for config loading and validation."""

    def test_config_env_override(self, monkeypatch, tmp_path):
        """Environment variables should override defaults."""
        monkeypatch.setenv("SMARTLIT_DB_PATH", str(tmp_path / "env.db"))
        monkeypatch.setenv("SMARTLIT_SCAN_DIR", str(tmp_path / "env_scan"))

        cfg = SmartLitConfig()
        assert cfg.database.path == str(tmp_path / "env.db")
        assert cfg.scan.scan_dir == str(tmp_path / "env_scan")

    def test_config_profile_loading(self, tmp_path):
        """Profile-based config should apply correctly."""
        from smartlit.config import load_config

        cfg = load_config(profile="dev")
        assert cfg is not None
        assert cfg.database.path is not None


# ---------------------------------------------------------------------------
# Test: Performance Baseline
# ---------------------------------------------------------------------------

class TestPerformanceBaseline:
    """Record stage timings for performance tracking."""

    def test_pipeline_stage_timings(self, integration_config, tmp_path):
        """Process a file and record how long each stage takes."""
        from smartlit.pipeline import Pipeline

        (tmp_path / "papers" / "sample2.pdf").unlink()
        pipe = Pipeline(config=integration_config)

        timings = {}

        def timed_parse(path, **kwargs):
            start = time.perf_counter()
            result = _make_parse_result()
            timings["parse"] = time.perf_counter() - start
            return result

        def timed_extract(**kwargs):
            start = time.perf_counter()
            result = _make_knowledge()
            timings["extract"] = time.perf_counter() - start
            return result

        def timed_write(knowledge, original_path, **kwargs):
            start = time.perf_counter()
            path = tmp_path / "vault" / f"{knowledge.title}.md"
            timings["save"] = time.perf_counter() - start
            return path

        with patch.object(pipe.pdf_processor, "process", side_effect=timed_parse), \
             patch.object(pipe.ai_engine, "extract", side_effect=timed_extract), \
             patch.object(pipe.obsidian_writer, "write", side_effect=timed_write):
            pipeline_start = time.perf_counter()
            stats = pipe.run()
            timings["total"] = time.perf_counter() - pipeline_start

        assert stats["processed"] == 1
        assert "parse" in timings
        assert "extract" in timings
        assert "save" in timings
        assert timings["total"] > 0

    def test_batch_processing_scalability(self, integration_config, tmp_path):
        """Batch processing should complete and track batch count."""
        from smartlit.pipeline import Pipeline

        papers = tmp_path / "papers"
        _replace_placeholder_pdfs(papers)
        for i in range(6):
            _write_text_pdf(papers / f"extra_{i}.pdf", f"Extra {i}")

        pipe = Pipeline(config=integration_config, batch_size=3)

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge()), \
             patch.object(pipe.obsidian_writer, "write", return_value=tmp_path / "vault" / "out.md"):
            stats = pipe.run()

        assert stats["scanned"] == 8  # 2 original + 6 extra
        assert stats["processed"] == 8
        assert stats["batches_processed"] >= 1


# ---------------------------------------------------------------------------
# Test: Concurrency Safety
# ---------------------------------------------------------------------------

class TestConcurrencySafety:
    """Test pipeline thread safety using sequential DB access."""

    def test_pipeline_concurrent_with_locking(self, integration_config, tmp_path):
        """Pipeline with max_concurrent=1 processes all records safely."""
        from smartlit.pipeline import Pipeline

        papers = tmp_path / "papers"
        _replace_placeholder_pdfs(papers)
        for i in range(10):
            _write_text_pdf(papers / f"paper_{i:03d}.pdf", f"Paper {i}")

        pipe = Pipeline(config=integration_config)

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge()), \
             patch.object(pipe.obsidian_writer, "write", return_value=tmp_path / "vault" / "out.md"):
            stats = pipe.run()

        assert stats["scanned"] == 12  # 2 original + 10 new
        assert stats["processed"] == 12
        assert stats["failed"] == 0

    def test_pipeline_status_transitions(self, integration_config, tmp_path):
        """Each record goes through the expected status transitions."""
        from smartlit.pipeline import Pipeline

        (tmp_path / "papers" / "sample2.pdf").unlink()
        pipe = Pipeline(config=integration_config)

        status_log = []
        original_update = pipe.db.update_status

        def logging_update_status(file_id, status, error_message=None):
            status_log.append((file_id, status))
            return original_update(file_id, status, error_message)

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge()), \
             patch.object(pipe.obsidian_writer, "write", return_value=tmp_path / "vault" / "out.md"), \
             patch.object(pipe.db, "update_status", side_effect=logging_update_status):
            stats = pipe.run()

        assert stats["processed"] == 1
        # Verify status progression: PARSING -> EXTRACTING -> SAVING -> COMPLETED
        statuses = [s.value for _, s in status_log]
        assert "parsing" in statuses
        assert "extracting" in statuses
        assert "saving" in statuses
        assert "completed" in statuses

    def test_pipeline_with_many_files(self, integration_config, tmp_path):
        """Process 30 files to stress-test the pipeline end-to-end."""
        from smartlit.pipeline import Pipeline

        for i in range(30):
            (tmp_path / "papers" / f"paper_{i:03d}.pdf").write_bytes(
                b"%PDF-1.4 fake content " + str(i).encode()
            )

        pipe = Pipeline(config=integration_config, batch_size=10)
        process_count = {"n": 0}

        def counting_extract(**kwargs):
            process_count["n"] += 1
            return _make_knowledge(title=f"Paper {process_count['n']}")

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", side_effect=counting_extract), \
             patch.object(pipe.obsidian_writer, "write", return_value=tmp_path / "vault" / "out.md"), \
             patch.object(pipe.pdf_cleaner, "clean", return_value=None), \
             patch.object(pipe.language_detector, "detect", return_value=DetectionResult(
                 language="ch", needs_ocr=False, confidence=1.0,
                 chars_per_page=200, printable_ratio=0.95,
             )), \
             patch.object(pipe.classifier, "classify_with_tags", return_value=ClassificationResult(
                 category="other", confidence=0.5, method="rule",
                 research_tags=["test"], archive_folder="未分类",
             )), \
             patch.object(pipe.vector_store, "add_documents", return_value=0):
            stats = pipe.run()

        assert stats["scanned"] == 32  # 2 original + 30 new
        assert stats["processed"] == 32
        assert stats["failed"] == 0
        assert process_count["n"] == 32
        assert stats["batches_processed"] >= 3  # batch_size=10, 32 records
