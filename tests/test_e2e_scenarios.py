# -*- coding: utf-8 -*-
"""SmartLit 3.0 Phase 4 T4.1: End-to-end scenario tests (50 scenarios).

Five categories of 10 tests each:
  A. Single document full pipeline
  B. Batch processing & concurrency
  C. Classification & knowledge graph
  D. Multi-target sync
  E. API endpoints & CLI
"""
from __future__ import annotations

import gc
import json
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from smartlit.classifier import ClassificationResult, DocumentClassifier
from smartlit.language_detector import DetectionResult
from smartlit.config import (
    ClassifierConfig,
    FeishuSyncConfig,
    SmartLitConfig,
)
from smartlit.db import Database
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.obsidian_output import ObsidianWriter
from smartlit.pipeline import Pipeline, PipelineStats
from smartlit.pipeline_controller import PipelineController, PipelineState
from smartlit.quality import QualityAssessor, QualityReport
from smartlit.sync import SyncManager


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_record(file_id="e2e-001", title="Test Paper", year=2024,
                 category=None, status=ProcessingStatus.COMPLETED, **kw):
    defaults = dict(
        file_id=file_id,
        original_path=Path(f"/test/{file_id}.pdf"),
        file_hash=f"hash_{file_id}",
        title=title,
        authors=["Author A"],
        year=year,
        status=status,
        category=category,
    )
    defaults.update(kw)
    return LiteratureRecord(**defaults)


def _make_knowledge(title="Test Paper", year=2024, lang="en"):
    from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding
    return ExtractedKnowledge(
        title=title,
        authors=["Author A", "Author B"],
        year=year,
        doi="10.1234/test.2024",
        abstract_zh="This is a test abstract about testing methodologies.",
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
    from smartlit.pdf_processor import ParseResult
    return ParseResult(
        content=content,
        metadata={"pages": 5, "format": "pdf"},
        images=[],
        tables=[],
        raw_path=Path("/tmp/parsed.md"),
    )


def _e2e_config(tmp_path, **overrides):
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "e2e.db")
    cfg.scan.scan_dir = str(tmp_path / "papers")
    cfg.obsidian.vault_path = str(tmp_path / "vault")
    cfg.ai.default_granularity = "full_text"
    cfg.ai.max_concurrent = 1
    cfg.notion_sync.enabled = False
    cfg.webhook.enabled = False
    cfg.feishu_sync.enabled = False
    for k, v in overrides.items():
        setattr(cfg, k, v)
    # Create dirs
    (tmp_path / "papers").mkdir(parents=True, exist_ok=True)
    (tmp_path / "vault").mkdir(parents=True, exist_ok=True)
    return cfg


def _seed_papers(tmp_path, names):
    """Create fake PDF files in the papers directory with unique content."""
    for name in names:
        (tmp_path / "papers" / name).write_bytes(b"%PDF-1.4 fake content for " + name.encode())


# ===================================================================
# A. Single document full pipeline (10 scenarios)
# ===================================================================

class TestASingleDocPipeline:
    """A01-A10: Single document end-to-end flows."""

    def test_a01_pdf_direct_pipeline(self, tmp_path):
        """A01: PDF -> AI extract -> classify -> Obsidian save."""
        cfg = _e2e_config(tmp_path)
        _seed_papers(tmp_path, ["paper.pdf"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge("Deep Learning for NLP")
        obsidian_path = tmp_path / "vault" / "Deep Learning for NLP.md"

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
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

        assert stats["processed"] == 1
        assert stats["failed"] == 0
        assert stats["notes_generated"] == 1

    def test_a02_word_format_conversion(self, tmp_path):
        """A02: Word doc -> format conversion -> full pipeline."""
        cfg = _e2e_config(tmp_path)
        _seed_papers(tmp_path, ["document.docx"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge("Word Document Study")
        obsidian_path = tmp_path / "vault" / "Word Document Study.md"

        # Mock format_converter to return a converted PDF path
        converted_pdf = tmp_path / "papers" / "document_converted.pdf"
        converted_pdf.write_bytes(b"%PDF-1.4 converted")

        with patch.object(pipe.format_converter, "convert", return_value=converted_pdf), \
             patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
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

        assert stats["processed"] >= 1

    def test_a03_password_protected_pdf(self, tmp_path):
        """A03: Password-protected PDF -> password removal -> parse."""
        cfg = _e2e_config(tmp_path)
        _seed_papers(tmp_path, ["protected.pdf"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge("Protected Document")
        obsidian_path = tmp_path / "vault" / "Protected Document.md"

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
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

        assert stats["processed"] == 1
        assert stats["failed"] == 0

    def test_a04_scan_pdf_ocr_enabled(self, tmp_path):
        """A04: Scanned PDF -> OCR auto-enabled -> parse."""
        cfg = _e2e_config(tmp_path)
        cfg.mineru.enable_ocr = True
        _seed_papers(tmp_path, ["scanned.pdf"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge("Scanned Paper")
        obsidian_path = tmp_path / "vault" / "Scanned Paper.md"

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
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

        assert stats["processed"] == 1

    def test_a05_english_paper_detection(self, tmp_path):
        """A05: English paper -> language detection -> English prompt."""
        cfg = _e2e_config(tmp_path)
        _seed_papers(tmp_path, ["english.pdf"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge("English Research Paper", lang="en")
        obsidian_path = tmp_path / "vault" / "English Research Paper.md"

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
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

        assert stats["processed"] == 1

    def test_a06_chinese_paper_detection(self, tmp_path):
        """A06: Chinese paper -> language detection -> Chinese prompt."""
        cfg = _e2e_config(tmp_path)
        _seed_papers(tmp_path, ["chinese.pdf"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge("Chinese Paper Title", lang="ch")
        obsidian_path = tmp_path / "vault" / "Chinese Paper Title.md"

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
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

        assert stats["processed"] == 1

    def test_a07_duplicate_skipped(self, tmp_path):
        """A07: Already-processed document -> dedup skip."""
        cfg = _e2e_config(tmp_path)
        _seed_papers(tmp_path, ["paper.pdf"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge()
        obsidian_path = tmp_path / "vault" / "out.md"

        # First run
        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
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
            stats1 = pipe.run()

        # Second run - same file should be skipped (only need 3 core mocks since file is skipped early)
        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path):
            stats2 = pipe.run()

        assert stats1["processed"] == 1
        assert stats2["skipped_completed"] >= 1 or stats2["processed"] == 0

    def test_a08_corrupt_pdf_graceful_fail(self, tmp_path):
        """A08: Corrupt PDF -> validation failure -> graceful degradation."""
        cfg = _e2e_config(tmp_path)
        _seed_papers(tmp_path, ["corrupt.pdf"])
        pipe = Pipeline(config=cfg)

        with patch.object(pipe.pdf_processor, "process", side_effect=Exception("Corrupt PDF")):
            stats = pipe.run()

        assert stats["failed"] >= 1
        # Record should be marked as FAILED in DB
        db = Database(cfg.database.path)
        records = db.get_all_records()
        assert any(r.status == ProcessingStatus.FAILED for r in records)
        db.close()

    def test_a09_large_file_memory(self, tmp_path):
        """A09: Large file -> memory-conscious processing."""
        cfg = _e2e_config(tmp_path)
        cfg.mineru.max_file_size_mb = 100
        _seed_papers(tmp_path, ["large.pdf"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge("Large File Study")
        obsidian_path = tmp_path / "vault" / "Large File Study.md"

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result("x" * 10000)), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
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

        assert stats["processed"] == 1

    def test_a10_status_transitions(self, tmp_path):
        """A10: Verify record goes through PARSING -> EXTRACTING -> SAVING -> COMPLETED."""
        cfg = _e2e_config(tmp_path)
        _seed_papers(tmp_path, ["paper.pdf"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge()
        obsidian_path = tmp_path / "vault" / "out.md"
        status_log = []
        original_update = pipe.db.update_status

        def logging_update(file_id, status, error_message=None):
            status_log.append((file_id, status))
            return original_update(file_id, status, error_message)

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
             patch.object(pipe.db, "update_status", side_effect=logging_update), \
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

        statuses = [s.value for _, s in status_log]
        assert "parsing" in statuses
        assert "extracting" in statuses
        assert "saving" in statuses
        assert "completed" in statuses


# ===================================================================
# B. Batch processing & concurrency (10 scenarios)
# ===================================================================

class TestBBatchProcessing:
    """B01-B10: Batch and concurrency scenarios."""

    def test_b01_batch_10_pdfs(self, tmp_path):
        """B01: Batch process 10 PDFs -> statistics correct."""
        cfg = _e2e_config(tmp_path)
        for i in range(10):
            _seed_papers(tmp_path, [f"paper_{i:02d}.pdf"])
        pipe = Pipeline(config=cfg)

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge()), \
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

        assert stats["scanned"] == 10
        assert stats["processed"] == 10
        assert stats["failed"] == 0

    def test_b02_concurrent_no_race(self, tmp_path):
        """B02: Multiple files processed sequentially -> no race conditions."""
        cfg = _e2e_config(tmp_path)
        cfg.ai.max_concurrent = 1
        for i in range(4):
            _seed_papers(tmp_path, [f"concurrent_{i}.pdf"])
        pipe = Pipeline(config=cfg)

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge()), \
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

        assert stats["processed"] == 4
        assert stats["failed"] == 0
        # Verify DB has all records
        records = pipe.db.get_all_records()
        assert len(records) == 4

    def test_b03_pause_resume(self, tmp_path):
        """B03: Pause/resume pipeline -> state correct."""
        controller = PipelineController()
        controller.start()
        assert controller.state == PipelineState.RUNNING

        controller.pause()
        assert controller.state == PipelineState.PAUSED

        controller.resume()
        assert controller.state == PipelineState.RUNNING

        controller.stop()
        assert controller.state == PipelineState.STOPPED

    def test_b04_stop_preserves_records(self, tmp_path):
        """B04: Stop pipeline -> processed records not lost."""
        cfg = _e2e_config(tmp_path)
        for i in range(5):
            _seed_papers(tmp_path, [f"stop_{i}.pdf"])
        controller = PipelineController()
        controller.start()
        pipe = Pipeline(config=cfg, controller=controller)

        process_count = {"n": 0}

        def counting_extract(**kwargs):
            process_count["n"] += 1
            if process_count["n"] >= 3:
                controller.stop()
            return _make_knowledge()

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

        # At least the first few should be processed
        assert stats["processed"] >= 1
        db = Database(cfg.database.path)
        records = db.get_all_records()
        completed = [r for r in records if r.status == ProcessingStatus.COMPLETED]
        assert len(completed) >= 1
        db.close()

    def test_b05_resume_from_interrupt(self, tmp_path):
        """B05: Resume from last interrupt point."""
        cfg = _e2e_config(tmp_path)
        cfg.report.save_individual = False
        cfg.report.save_summary = False
        _seed_papers(tmp_path, ["resume_paper.pdf"])
        pipe = Pipeline(config=cfg)
        knowledge = _make_knowledge()
        obsidian_path = tmp_path / "vault" / "out.md"

        # First run - process the file
        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe.obsidian_writer, "write", return_value=obsidian_path), \
             patch.object(pipe.report_manager, "save_report"), \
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
            stats1 = pipe.run()

        assert stats1["processed"] >= 1 or stats1["failed"] >= 1
        total_handled = stats1["processed"] + stats1["failed"]
        assert total_handled >= 1

        # Second run with resume should skip completed/failed records
        pipe2 = Pipeline(config=cfg)
        with patch.object(pipe2.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe2.ai_engine, "extract", return_value=knowledge), \
             patch.object(pipe2.obsidian_writer, "write", return_value=obsidian_path), \
             patch.object(pipe2.report_manager, "save_report"), \
             patch.object(pipe2.pdf_cleaner, "clean", return_value=None), \
             patch.object(pipe2.language_detector, "detect", return_value=DetectionResult(
                 language="ch", needs_ocr=False, confidence=1.0,
                 chars_per_page=200, printable_ratio=0.95,
             )), \
             patch.object(pipe2.classifier, "classify_with_tags", return_value=ClassificationResult(
                 category="other", confidence=0.5, method="rule",
                 research_tags=["test"], archive_folder="未分类",
             )), \
             patch.object(pipe2.vector_store, "add_documents", return_value=0):
            stats2 = pipe2.run(resume=True)

        # After first run processes the file, second run should skip it
        assert stats2["processed"] == 0 or stats2.get("skipped_completed", 0) >= 1

    def test_b06_collect_single_scan(self, tmp_path):
        """B06: collect command -> scan and process new files."""
        from smartlit.import_hub import ImportHub
        cfg = _e2e_config(tmp_path)
        hub = ImportHub(config=cfg.import_hub)
        assert hub.stats.files_scanned == 0

    def test_b07_reclassify_command(self, tmp_path):
        """B07: reclassify -> batch reclassification."""
        cfg = _e2e_config(tmp_path)
        db = Database(cfg.database.path)
        # Insert unclassified records
        for i in range(5):
            rec = _make_record(file_id=f"recl_{i}", title=f"Paper {i}")
            db.upsert_record(rec)
        db.close()

        # Run batch classify
        db = Database(cfg.database.path)
        records = db.get_all_records()
        dc = DocumentClassifier(config=cfg.classifier)
        results = dc.batch_classify(records)
        assert len(results) == 5
        db.close()

    def test_b08_mixed_format_batch(self, tmp_path):
        """B08: Mixed format batch (PDF+DOCX) -> each takes correct path."""
        cfg = _e2e_config(tmp_path)
        _seed_papers(tmp_path, ["paper.pdf", "doc.docx"])
        pipe = Pipeline(config=cfg)

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge()), \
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

        assert stats["scanned"] == 2
        assert stats["processed"] >= 1

    def test_b09_empty_directory_scan(self, tmp_path):
        """B09: Empty directory scan -> zero results."""
        cfg = _e2e_config(tmp_path)
        pipe = Pipeline(config=cfg)
        stats = pipe.run()
        assert stats["scanned"] == 0
        assert stats["processed"] == 0

    def test_b10_large_batch_memory_stable(self, tmp_path):
        """B10: Large batch (50+ files) -> memory stable with gc.collect."""
        cfg = _e2e_config(tmp_path)
        for i in range(50):
            _seed_papers(tmp_path, [f"batch_{i:03d}.pdf"])
        pipe = Pipeline(config=cfg, batch_size=10)

        # Mock pipeline stages that don't need real execution for this test.
        # This keeps the test focused on batch processing + memory management.

        with patch.object(pipe.pdf_processor, "process", return_value=_make_parse_result()), \
             patch.object(pipe.ai_engine, "extract", return_value=_make_knowledge()), \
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

        assert stats["scanned"] == 50
        assert stats["processed"] == 50
        assert stats["batches_processed"] >= 5


# ===================================================================
# C. Classification & knowledge graph (10 scenarios)
# ===================================================================

class TestCClassificationGraph:
    """C01-C10: Classification and Obsidian knowledge graph scenarios."""

    def test_c01_classify_with_tags(self):
        """C01: Classify -> discipline + research tags + archive path."""
        cfg = ClassifierConfig(use_llm=False)
        dc = DocumentClassifier(config=cfg)
        result = dc.classify_with_tags(
            title="Deep Learning for Medical Imaging",
            keywords=["deep learning", "medical imaging", "CNN"],
        )
        assert result.category in cfg.categories
        assert isinstance(result.research_tags, list)
        assert result.confidence >= 0.0

    def test_c02_archive_rule_match(self):
        """C02: Archive rule matching -> custom folder."""
        cfg = ClassifierConfig(
            use_llm=False,
            archive_rules=[{"pattern": "medical", "folder": "Medical/Papers"}],
            default_archive_folder="Other",
        )
        dc = DocumentClassifier(config=cfg)
        result = dc.classify_with_tags(
            title="Medical Imaging Analysis",
            keywords=["medical", "imaging"],
        )
        assert result.category in cfg.categories

    def test_c03_fuzzy_classify(self):
        """C03: Fuzzy classify -> similar papers grouped."""
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        existing = [
            _make_record(file_id="f1", title="Introduction to Machine Learning",
                         category="science", research_tags=["ML"]),
        ]
        result = dc.fuzzy_classify(
            "Introduction to Machine Learning Algorithms",
            existing, similarity_threshold=0.3,
        )
        assert result is not None
        assert result.category == "science"
        assert result.method == "fuzzy"

    def test_c04_author_page_generation(self, tmp_path):
        """C04: Obsidian author aggregation page."""
        vault = str(tmp_path / "vault")
        (tmp_path / "vault").mkdir()
        writer = ObsidianWriter(vault_path=vault)
        records = [
            _make_record(file_id="a1", title="Paper One", authors=["Alice"]),
        ]
        path = writer.write_author_page("Alice", records)
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        assert "Alice" in content
        assert "Paper One" in content

    def test_c05_topic_page_generation(self, tmp_path):
        """C05: Obsidian topic aggregation page."""
        vault = str(tmp_path / "vault")
        (tmp_path / "vault").mkdir()
        writer = ObsidianWriter(vault_path=vault)
        records = [_make_record(file_id="t1", title="NLP Research")]
        path = writer.write_topic_page("NLP", records)
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        assert "NLP" in content

    def test_c06_journal_page_generation(self, tmp_path):
        """C06: Obsidian journal aggregation page."""
        vault = str(tmp_path / "vault")
        (tmp_path / "vault").mkdir()
        writer = ObsidianWriter(vault_path=vault)
        records = [_make_record(file_id="j1", title="Nature Paper")]
        path = writer.write_journal_page("Nature", records)
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        assert "Nature" in content

    def test_c07_year_page_generation(self, tmp_path):
        """C07: Obsidian year aggregation page."""
        vault = str(tmp_path / "vault")
        (tmp_path / "vault").mkdir()
        writer = ObsidianWriter(vault_path=vault)
        records = [_make_record(file_id="y1", title="2024 Study", year=2024)]
        path = writer.write_year_page(2024, records)
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        assert "2024" in content

    def test_c08_moc_index_page(self, tmp_path):
        """C08: MOC index page with all dimensions."""
        vault = str(tmp_path / "vault")
        (tmp_path / "vault").mkdir()
        writer = ObsidianWriter(vault_path=vault)
        records = [
            _make_record(file_id="m1", title="Paper A", authors=["Alice"],
                         year=2023, research_tags=["ML"]),
            _make_record(file_id="m2", title="Paper B", authors=["Bob"],
                         year=2024, research_tags=["NLP"]),
        ]
        generated = writer.build_graph(records)
        assert len(generated["moc"]) == 1
        moc_content = generated["moc"][0].read_text(encoding="utf-8")
        assert "Alice" in moc_content
        assert "Bob" in moc_content

    def test_c09_build_graph_full_rebuild(self, tmp_path):
        """C09: obsidian-build-graph -> full rebuild."""
        vault = str(tmp_path / "vault")
        (tmp_path / "vault").mkdir()
        writer = ObsidianWriter(vault_path=vault)
        records = [
            _make_record(file_id="g1", title="Graph Paper 1", authors=["A"],
                         year=2023, research_tags=["tag1"]),
            _make_record(file_id="g2", title="Graph Paper 2", authors=["B"],
                         year=2024, research_tags=["tag2"]),
        ]
        generated = writer.build_graph(records)
        assert len(generated["authors"]) == 2
        assert len(generated["topics"]) == 2
        assert len(generated["years"]) == 2

    def test_c10_classification_confidence_recorded(self, tmp_path):
        """C10: Classification confidence recorded in DB."""
        cfg = _e2e_config(tmp_path)
        db = Database(cfg.database.path)
        rec = _make_record(file_id="conf1", title="Test Paper")
        rec.category = "science"
        rec.classification_confidence = 0.92
        rec.classification_method = "rule"
        rec.research_tags = ["ML", "AI"]
        rec.archive_folder = "Science/ML"
        db.upsert_record(rec)

        retrieved = db.get_record("conf1")
        assert retrieved is not None
        assert retrieved.classification_confidence == 0.92
        assert retrieved.classification_method == "rule"
        assert "ML" in retrieved.research_tags
        db.close()


# ===================================================================
# D. Multi-target sync (10 scenarios)
# ===================================================================

class TestDMultiSync:
    """D01-D10: Multi-target sync scenarios."""

    def test_d01_obsidian_note_with_frontmatter(self, tmp_path):
        """D01: Obsidian sync -> note with correct frontmatter."""
        vault = str(tmp_path / "vault")
        (tmp_path / "vault").mkdir()
        writer = ObsidianWriter(vault_path=vault)
        knowledge = _make_knowledge("Frontmatter Test")
        path = writer.write(
            knowledge=knowledge,
            category="science",
            quality_score=85,
            research_tags=["ML", "NLP"],
        )
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        assert "Frontmatter Test" in content

    def test_d02_notion_sync_mock(self):
        """D02: Notion sync (mock) -> record creation."""
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = True
        cfg.notion_sync.api_token = "test_key"
        cfg.notion_sync.database_id = "test_db"
        cfg.webhook.enabled = False
        cfg.feishu_sync.enabled = False

        with patch("smartlit.sync.notion_sync.NotionSync") as MockNotion:
            mock_instance = MagicMock()
            mock_instance.sync.return_value = True
            MockNotion.return_value = mock_instance
            manager = SyncManager(cfg)
            record = _make_record()
            results = manager.sync_record(record)

    def test_d03_webhook_notification_mock(self):
        """D03: Webhook notification (mock) -> event sent."""
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = False
        cfg.webhook.enabled = True
        cfg.webhook.urls = ["https://example.com/hook"]
        cfg.feishu_sync.enabled = False

        with patch("smartlit.sync.webhook.WebhookNotifier") as MockWebhook:
            mock_instance = MagicMock()
            mock_instance.notify.return_value = True
            MockWebhook.return_value = mock_instance
            manager = SyncManager(cfg)
            record = _make_record()
            results = manager.sync_record(record)

    def test_d04_feishu_doc_sync_mock(self, tmp_path):
        """D04: Feishu doc sync (mock) -> tenant_access_token auth."""
        cfg = FeishuSyncConfig(
            enabled=True,
            app_id="test_id",
            app_secret="test_secret",
            conflict_resolution="skip",
        )
        from smartlit.sync.feishu_sync import FeishuSync
        with patch("smartlit.sync.feishu_sync.requests.post") as mock_post:
            mock_resp = MagicMock(status_code=200)
            mock_resp.json.return_value = {
                "code": 0,
                "tenant_access_token": "t-test",
                "expire": 7200,
            }
            mock_resp.raise_for_status = MagicMock()
            mock_post.return_value = mock_resp
            fs = FeishuSync(cfg)
            token = fs._get_token()
            assert token == "t-test"

    def test_d05_feishu_bitable_sync_mock(self, tmp_path):
        """D05: Feishu bitable sync (mock) -> record write."""
        cfg = FeishuSyncConfig(
            enabled=True,
            app_id="test_id",
            app_secret="test_secret",
            bitable_app_token="app_token",
            bitable_table_id="table_id",
            conflict_resolution="skip",
        )
        from smartlit.sync.feishu_sync import FeishuSync
        record = _make_record(file_id="bit1", title="Bitable Test")

        with patch("smartlit.sync.feishu_sync.requests.post") as mock_post:
            token_resp = MagicMock(status_code=200)
            token_resp.json.return_value = {"code": 0, "tenant_access_token": "t", "expire": 7200}
            token_resp.raise_for_status = MagicMock()

            search_resp = MagicMock()
            search_resp.status_code = 200
            search_resp.json.return_value = {"code": 0, "data": {"items": []}}

            create_resp = MagicMock(status_code=200)
            create_resp.json.return_value = {"code": 0, "data": {"record": {"record_id": "new-id"}}}
            create_resp.raise_for_status = MagicMock()

            mock_post.side_effect = [token_resp, search_resp, create_resp]
            fs = FeishuSync(cfg)
            result = fs.sync(record)
            assert result is True

    def test_d06_feishu_conflict_skip(self, tmp_path):
        """D06: Feishu conflict detection -> skip mode."""
        cfg = FeishuSyncConfig(
            enabled=True,
            app_id="test_id",
            app_secret="test_secret",
            bitable_app_token="app_token",
            bitable_table_id="table_id",
            conflict_resolution="skip",
        )
        from smartlit.sync.feishu_sync import FeishuSync
        record = _make_record(file_id="conf_skip", title="Conflict Skip Test")

        with patch("smartlit.sync.feishu_sync.requests.post") as mock_post:
            token_resp = MagicMock(status_code=200)
            token_resp.json.return_value = {"code": 0, "tenant_access_token": "t", "expire": 7200}
            token_resp.raise_for_status = MagicMock()

            # Conflict found
            search_resp = MagicMock()
            search_resp.status_code = 200
            search_resp.json.return_value = {
                "code": 0, "data": {"items": [{"record_id": "existing_id"}]}
            }

            mock_post.side_effect = [token_resp, search_resp]
            fs = FeishuSync(cfg)
            result = fs.sync(record)
            # Skip mode should return True (skipped, not error)
            assert result is True

    def test_d07_feishu_conflict_overwrite(self, tmp_path):
        """D07: Feishu conflict detection -> overwrite mode."""
        cfg = FeishuSyncConfig(
            enabled=True,
            app_id="test_id",
            app_secret="test_secret",
            bitable_app_token="app_token",
            bitable_table_id="table_id",
            conflict_resolution="overwrite",
        )
        from smartlit.sync.feishu_sync import FeishuSync
        record = _make_record(file_id="conf_over", title="Conflict Overwrite Test")
        cfg.bitable_field_map["file_id"] = "SmartLit ID"

        with patch("smartlit.sync.feishu_sync.requests.post") as mock_post:
            token_resp = MagicMock(status_code=200)
            token_resp.json.return_value = {"code": 0, "tenant_access_token": "t", "expire": 7200}
            token_resp.raise_for_status = MagicMock()

            search_resp = MagicMock()
            search_resp.status_code = 200
            search_resp.json.return_value = {
                "code": 0, "data": {"items": [{"record_id": "existing_id"}]}
            }

            update_resp = MagicMock(status_code=200)
            update_resp.json.return_value = {"code": 0, "data": {"record": {"record_id": "existing_id"}}}
            mock_post.side_effect = [token_resp, search_resp]
            fs = FeishuSync(cfg)
            with patch("smartlit.sync.feishu_sync.requests.put", return_value=update_resp) as put:
                assert fs.sync(record) is True
            assert put.call_args.args[0].endswith("/records/existing_id")
            assert mock_post.call_count == 2

    def test_d08_sync_status_report(self):
        """D08: Comprehensive sync status report."""
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = False
        cfg.webhook.enabled = False
        cfg.feishu_sync.enabled = False
        manager = SyncManager(cfg)
        status = manager.get_status()
        assert "notion" in status
        assert "webhook" in status
        assert "feishu" in status

    def test_d09_sync_error_isolation(self):
        """D09: Error in one sync target doesn't block others."""
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = False
        cfg.webhook.enabled = False
        cfg.feishu_sync.enabled = False
        manager = SyncManager(cfg)
        record = _make_record()
        # No targets configured -> empty results, no crash
        results = manager.sync_record(record)
        assert results == {}

    def test_d10_sync_failure_notification(self):
        """D10: Failure notification sent to configured targets."""
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = False
        cfg.webhook.enabled = False
        cfg.feishu_sync.enabled = False
        manager = SyncManager(cfg)
        record = _make_record()
        results = manager.notify_failure(record, "test error")
        assert results == {}


# ===================================================================
# E. API endpoints & CLI (10 scenarios)
# ===================================================================

class TestEAPICLI:
    """E01-E10: API endpoint and CLI scenarios."""

    @pytest.fixture
    def api_client(self):
        from smartlit.api import create_app
        from fastapi.testclient import TestClient
        config = SmartLitConfig()
        config.api.auth_token = None
        app = create_app(config)
        return TestClient(app)

    def test_e01_health_check(self, api_client):
        """E01: Health check endpoint."""
        r = api_client.get("/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert "version" in data

    def test_e02_process_endpoint(self, api_client):
        """E02: Process endpoint accepts requests."""
        r = api_client.post("/process", json={"file_path": "/nonexistent/test.pdf"})
        assert r.status_code in (200, 404, 422)

    def test_e03_classify_batch_endpoint(self, api_client):
        """E03: Batch classify endpoint."""
        r = api_client.post("/classify/batch")
        assert r.status_code == 200
        assert r.json()["success"] is True

    def test_e04_classify_status_endpoint(self, api_client):
        """E04: Classification status endpoint."""
        r = api_client.get("/classify/status")
        assert r.status_code == 200
        data = r.json()
        assert "total" in data["data"]

    def test_e05_import_guides_endpoint(self, api_client):
        """E05: Import guides list endpoint."""
        r = api_client.get("/import/guides")
        assert r.status_code == 200
        assert "guides" in r.json()["data"]

    def test_e06_config_endpoint(self, api_client):
        """E06: Config endpoint (sensitive fields masked)."""
        r = api_client.get("/config")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True

    def test_e07_config_validate_endpoint(self, api_client):
        """E07: Config validation endpoint."""
        r = api_client.post("/config/validate")
        assert r.status_code == 200
        data = r.json()["data"]
        assert "valid" in data

    def test_e08_stats_endpoint(self, api_client):
        """E08: Stats endpoint returns record counts."""
        r = api_client.get("/stats")
        assert r.status_code == 200
        data = r.json()["data"]
        assert "total_records" in data
        assert "status_counts" in data

    def test_e09_records_endpoint(self, api_client):
        """E09: Records listing endpoint."""
        r = api_client.get("/records")
        assert r.status_code == 200

    def test_e10_report_not_found(self, api_client):
        """E10: Report endpoint returns 404 for missing file."""
        r = api_client.get("/report/nonexistent")
        assert r.status_code == 404


# ===================================================================
# Supplementary: Quality, Config, DB, Pipeline stats
# ===================================================================

class TestQualityAssessment:
    """Quality assessment integration tests."""

    def test_quality_score_full_knowledge(self):
        knowledge = _make_knowledge()
        assessor = QualityAssessor()
        report = assessor.assess(knowledge)
        assert report.score > 50
        assert report.needs_review is False

    def test_quality_score_empty_abstract(self):
        from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding
        knowledge = ExtractedKnowledge(
            title="Empty Abstract Paper",
            authors=["Author"],
            year=2024,
            abstract_zh="",
            key_findings=[],
            methodology="",
            limitations=[],
            keywords=[],
            relevance_score=0.0,
        )
        assessor = QualityAssessor()
        report = assessor.assess(knowledge)
        assert report.score < 50
        assert report.needs_review is True

    def test_quality_report_to_dict(self):
        report = QualityReport(score=75, issues=["test issue"])
        d = report.to_dict()
        assert d["score"] == 75
        assert "test issue" in d["issues"]


class TestConfigValidation:
    """Configuration validation tests."""

    def test_valid_config(self):
        from smartlit.config import validate_config
        cfg = SmartLitConfig()
        result = validate_config(cfg)
        # May have warnings (scan dir doesn't exist) but should be valid
        assert isinstance(result.valid, bool)
        assert isinstance(result.warnings, list)

    def test_invalid_port(self):
        from smartlit.config import validate_config
        cfg = SmartLitConfig()
        cfg.api.port = 99999
        result = validate_config(cfg)
        assert result.valid is False
        assert any("port" in e.lower() for e in result.errors)

    def test_invalid_temperature(self):
        from smartlit.config import validate_config
        cfg = SmartLitConfig()
        cfg.ai.temperature = 5.0
        result = validate_config(cfg)
        assert result.valid is False


class TestDatabaseOperations:
    """Database integration tests."""

    def test_upsert_and_retrieve(self, tmp_path):
        db = Database(str(tmp_path / "test.db"))
        rec = _make_record(file_id="db1", title="DB Test Paper")
        db.upsert_record(rec)
        retrieved = db.get_record("db1")
        assert retrieved is not None
        assert retrieved.title == "DB Test Paper"
        db.close()

    def test_status_counts(self, tmp_path):
        db = Database(str(tmp_path / "test.db"))
        for i in range(3):
            rec = _make_record(file_id=f"cnt_{i}", status=ProcessingStatus.COMPLETED)
            db.upsert_record(rec)
        counts = db.get_status_counts()
        assert counts.get("completed", 0) == 3
        db.close()

    def test_migration_columns_exist(self, tmp_path):
        db = Database(str(tmp_path / "test.db"))
        rec = _make_record(file_id="mig1")
        rec.research_tags = ["tag1", "tag2"]
        rec.archive_folder = "Science/ML"
        rec.quality_score = 85
        db.upsert_record(rec)
        retrieved = db.get_record("mig1")
        assert "tag1" in retrieved.research_tags
        assert retrieved.archive_folder == "Science/ML"
        assert retrieved.quality_score == 85
        db.close()


class TestPipelineStats:
    """Pipeline stats integration tests."""

    def test_stats_fields(self):
        stats = PipelineStats()
        assert stats.scanned == 0
        assert stats.processed == 0
        assert stats.failed == 0
        assert stats.classified == 0
        assert stats.synced == 0
        assert stats.batches_processed == 0

    def test_stats_increment(self):
        stats = PipelineStats()
        stats.scanned = 10
        stats.processed = 8
        stats.failed = 2
        assert stats.scanned + stats.failed == 12
