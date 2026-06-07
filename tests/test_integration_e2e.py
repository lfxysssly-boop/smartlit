"""End-to-end integration tests for Phase 4 (T4.7)."""
from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from smartlit.classifier import DocumentClassifier, ClassificationResult
from smartlit.config import SmartLitConfig, ClassifierConfig, SchedulerConfig
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.prompt_generator import PromptGenerator
from smartlit.scheduler import ScanScheduler
from smartlit.sync import SyncManager


def _make_record(**kwargs) -> LiteratureRecord:
    defaults = {
        "file_id": "e2e-001",
        "original_path": Path("/test/paper.pdf"),
        "file_hash": "hash_e2e",
        "title": "Test Paper",
        "authors": ["Author A"],
        "year": 2024,
        "status": ProcessingStatus.COMPLETED,
    }
    defaults.update(kwargs)
    return LiteratureRecord(**defaults)


class TestClassifierIntegration:
    """Integration tests for classifier with config."""

    def test_classifier_from_config(self):
        cfg = SmartLitConfig()
        classifier = DocumentClassifier(config=cfg.classifier)
        result = classifier.classify(title="Deep Learning for Medical Diagnosis")
        assert result.category in cfg.classifier.categories
        assert 0.0 <= result.confidence <= 1.0

    def test_classifier_respects_disabled(self):
        cfg = SmartLitConfig()
        cfg.classifier.enabled = False
        classifier = DocumentClassifier(config=cfg.classifier)
        result = classifier.classify(title="Medical Research")
        assert result.method == "disabled"

    def test_classifier_rule_only_mode(self):
        cfg = SmartLitConfig()
        cfg.classifier.use_llm = False
        classifier = DocumentClassifier(config=cfg.classifier)
        result = classifier.classify(title="Legal Precedent Analysis")
        assert result.method == "rule"
        assert result.category == "law"


class TestSchedulerIntegration:
    """Integration tests for scheduler."""

    def test_scheduler_with_pipeline(self):
        mock_pipeline = MagicMock(return_value={"processed": 1})
        cfg = SchedulerConfig(enabled=False)
        scheduler = ScanScheduler(config=cfg, scan_fn=mock_pipeline)
        scheduler._execute_scan()
        mock_pipeline.assert_called_once()

    def test_scheduler_status_after_runs(self):
        mock_fn = MagicMock()
        scheduler = ScanScheduler(scan_fn=mock_fn)
        scheduler._execute_scan()
        scheduler._execute_scan()
        status = scheduler.status()
        assert status["total_runs"] == 2
        assert status["total_errors"] == 0
        assert status["last_run"] is not None


class TestSyncIntegration:
    """Integration tests for sync manager."""

    def test_sync_manager_no_targets(self):
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = False
        cfg.webhook.enabled = False
        manager = SyncManager(cfg)
        assert manager.has_targets is False
        record = _make_record()
        results = manager.sync_record(record)
        assert results == {}

    def test_sync_manager_failure_notification(self):
        cfg = SmartLitConfig()
        cfg.webhook.enabled = False
        manager = SyncManager(cfg)
        record = _make_record()
        results = manager.notify_failure(record, "test error")
        assert results == {}


class TestPromptGeneratorIntegration:
    """Integration tests for prompt generator."""

    def test_generate_fallback_template(self):
        tmp = tempfile.mkdtemp()
        tmpl_dir = Path(tmp) / "templates"
        tmpl_dir.mkdir()
        from smartlit.prompt_manager import PromptManager
        pm = PromptManager(template_dir=str(tmpl_dir))
        gen = PromptGenerator(prompt_manager=pm, template_dir=str(tmpl_dir))
        result = gen.generate_for_discipline("psychology")
        assert result is not None
        assert "system_prompt" in result
        assert "{content}" in result["user_prompt_template"]
        # Verify file was saved
        assert (tmpl_dir / "psychology.yaml").exists()

    def test_validate_roundtrip(self):
        tmp = tempfile.mkdtemp()
        tmpl_dir = Path(tmp) / "templates"
        tmpl_dir.mkdir()
        from smartlit.prompt_manager import PromptManager
        import yaml
        pm = PromptManager(template_dir=str(tmpl_dir))
        gen = PromptGenerator(prompt_manager=pm, template_dir=str(tmpl_dir))
        tmpl = gen._generate_fallback("test_discipline")
        gen._save_template("test_discipline", tmpl)
        # Reload and validate
        with open(tmpl_dir / "test_discipline.yaml") as f:
            data = yaml.safe_load(f)
        assert gen.validate_template(data) is True


class TestModelsPhase4:
    """Test LiteratureRecord Phase 4 fields."""

    def test_record_has_phase4_fields(self):
        record = _make_record()
        assert hasattr(record, 'category')
        assert hasattr(record, 'classification_confidence')
        assert hasattr(record, 'classification_method')
        assert hasattr(record, 'last_stage')

    def test_record_set_classification(self):
        record = _make_record()
        record.category = "medical"
        record.classification_confidence = 0.9
        record.classification_method = "llm"
        record.last_stage = "classification"
        assert record.category == "medical"
        assert record.classification_confidence == 0.9


class TestPipelineStatsPhase4:
    """Test PipelineStats Phase 4 fields."""

    def test_stats_has_phase4_fields(self):
        from smartlit.pipeline import PipelineStats
        stats = PipelineStats()
        assert hasattr(stats, 'classified')
        assert hasattr(stats, 'classification_failed')
        assert hasattr(stats, 'synced')
        assert hasattr(stats, 'sync_failed')
        assert stats.classified == 0
        assert stats.synced == 0


class TestDbPhase4:
    """Test DB Phase 4 fields."""

    def test_db_has_new_columns(self):
        from smartlit.db import Database
        import tempfile
        tmp = tempfile.mktemp(suffix=".db")
        db = Database(tmp)
        record = _make_record()
        record.category = "science"
        record.classification_confidence = 0.85
        record.last_stage = "completed"
        db.upsert_record(record)
        retrieved = db.get_record(record.file_id)
        assert retrieved is not None
        assert retrieved.category == "science"
        assert retrieved.classification_confidence == 0.85
        assert retrieved.last_stage == "completed"
        db.close()
        import os
        os.unlink(tmp)
