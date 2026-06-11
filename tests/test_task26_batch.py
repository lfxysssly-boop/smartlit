"""Tests for Task 26: Batch processing optimization."""
import gc
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.pipeline import Pipeline, PipelineStats
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.config import SmartLitConfig


@pytest.fixture
def tmp_config(tmp_path):
    """Create a minimal config for testing."""
    db_path = str(tmp_path / "test.db")
    cfg = SmartLitConfig()
    cfg.database.path = db_path
    cfg.scan.scan_dir = str(tmp_path / "empty")
    cfg.obsidian.vault_path = str(tmp_path / "vault")
    return cfg


class TestBatchSplitting:
    """Test batch_size splitting logic."""

    def test_zero_batch_size_single_batch(self, tmp_config):
        """batch_size=0 means all records in one batch."""
        pipeline = Pipeline(config=tmp_config, batch_size=0)
        records = [MagicMock() for _ in range(10)]
        batches = pipeline._get_batches(records)
        assert len(batches) == 1
        assert len(batches[0]) == 10

    def test_batch_size_splits_evenly(self, tmp_config):
        """Even split when records divisible by batch_size."""
        pipeline = Pipeline(config=tmp_config, batch_size=3)
        records = [MagicMock() for _ in range(9)]
        batches = pipeline._get_batches(records)
        assert len(batches) == 3
        assert all(len(b) == 3 for b in batches)

    def test_batch_size_splits_with_remainder(self, tmp_config):
        """Last batch has fewer records when not evenly divisible."""
        pipeline = Pipeline(config=tmp_config, batch_size=3)
        records = [MagicMock() for _ in range(10)]
        batches = pipeline._get_batches(records)
        assert len(batches) == 4
        assert len(batches[0]) == 3
        assert len(batches[-1]) == 1

    def test_batch_size_larger_than_records(self, tmp_config):
        """When batch_size > len(records), single batch."""
        pipeline = Pipeline(config=tmp_config, batch_size=100)
        records = [MagicMock() for _ in range(5)]
        batches = pipeline._get_batches(records)
        assert len(batches) == 1

    def test_empty_records(self, tmp_config):
        """Empty records list produces empty batch list."""
        pipeline = Pipeline(config=tmp_config, batch_size=3)
        batches = pipeline._get_batches([])
        assert len(batches) == 0

    def test_batch_size_one(self, tmp_config):
        """batch_size=1 produces one record per batch."""
        pipeline = Pipeline(config=tmp_config, batch_size=1)
        records = [MagicMock() for _ in range(4)]
        batches = pipeline._get_batches(records)
        assert len(batches) == 4
        assert all(len(b) == 1 for b in batches)


class TestBatchStats:
    """Test that batch processing tracks stats correctly."""

    def test_batches_processed_counted(self, tmp_config):
        """PipelineStats should track number of batches processed."""
        stats = PipelineStats()
        assert stats.batches_processed == 0

    def test_pipeline_default_batch_size(self, tmp_config):
        """Default batch_size should be 0 (no batching)."""
        pipeline = Pipeline(config=tmp_config)
        assert pipeline.batch_size == 0

    def test_pipeline_custom_batch_size(self, tmp_config):
        """Custom batch_size should be accepted."""
        pipeline = Pipeline(config=tmp_config, batch_size=5)
        assert pipeline.batch_size == 5


class TestBatchProgressPersistence:
    """Test that batch processing uses DB for progress persistence."""

    def test_pending_records_are_progress(self, tmp_config):
        """Records in PENDING state serve as persisted progress markers."""
        from smartlit.db import Database

        db = Database(tmp_config.database.path)
        record = LiteratureRecord(
            file_id="test-001",
            original_path=Path("/fake/file.pdf"),
            file_hash="abc123",
            status=ProcessingStatus.PENDING,
        )
        db.upsert_record(record)
        pending = db.get_pending_records()
        assert len(pending) == 1
        assert pending[0].file_id == "test-001"
        db.close()

    def test_failed_records_retrievable(self, tmp_config):
        """Failed records can be retrieved for retry."""
        from smartlit.db import Database

        db = Database(tmp_config.database.path)
        record = LiteratureRecord(
            file_id="test-002",
            original_path=Path("/fake/file2.pdf"),
            file_hash="def456",
            status=ProcessingStatus.FAILED,
            error_message="Test error",
        )
        db.upsert_record(record)
        failed = db.get_failed_records()
        assert len(failed) == 1
        db.close()


class TestBatchResourceCleanup:
    """Test that gc.collect is called between batches."""

    def test_gc_collect_called_between_batches(self, tmp_config):
        """Verify gc.collect is invoked during batch processing."""
        pipeline = Pipeline(config=tmp_config, batch_size=1)
        records = [
            LiteratureRecord(
                file_id=f"test-{i}",
                original_path=Path(f"/fake/file{i}.pdf"),
                file_hash=f"hash{i}",
            )
            for i in range(3)
        ]
        stats = PipelineStats()

        with patch.object(pipeline, "_process_concurrent") as mock_proc:
            with patch.object(pipeline.memory_pool, "maybe_gc") as mock_gc:
                pipeline._process_with_batches(records, stats)

        # memory_pool.maybe_gc should be called once per batch (3 batches)
        assert mock_gc.call_count == 3
        assert stats.batches_processed == 3
