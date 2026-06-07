"""Tests for error recovery and checkpoint resume (Task 18)."""
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.pipeline import Pipeline, PipelineStats
from smartlit.models import LiteratureRecord, ProcessingStatus
from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding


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


def _seed_record(pipe, file_id, status, hash_val=None, error_msg=None):
    """Insert a record into the database."""
    record = LiteratureRecord(
        file_id=file_id,
        original_path=Path(f"/fake/{file_id}.pdf"),
        file_hash=hash_val or f"hash_{file_id}",
        status=status,
        error_message=error_msg,
    )
    pipe.db.upsert_record(record)
    return record


def test_resume_processes_pending_records(pipeline_env):
    """Resume mode should process pending records from DB, not scan."""
    pipe = Pipeline(**pipeline_env)
    _seed_record(pipe, "p1", ProcessingStatus.PENDING)

    with patch.object(pipe, "_process_single") as mock_proc:
        stats = pipe.run(resume=True)

    assert stats["scanned"] == 1
    mock_proc.assert_called_once()


def test_retry_failed_processes_only_failed(pipeline_env):
    """Retry mode should re-process only failed records."""
    pipe = Pipeline(**pipeline_env)
    _seed_record(pipe, "f1", ProcessingStatus.FAILED, error_msg="err1")
    _seed_record(pipe, "f2", ProcessingStatus.FAILED, error_msg="err2")

    with patch.object(pipe, "_process_single") as mock_proc:
        stats = pipe.run(retry_failed=True)

    assert stats["retried_failed"] == 2
    assert mock_proc.call_count == 2


def test_retry_failed_empty_db(pipeline_env):
    """Retry mode with no failed records returns zero stats."""
    pipe = Pipeline(**pipeline_env)
    stats = pipe.run(retry_failed=True)
    assert stats["retried_failed"] == 0
    assert stats["failed"] == 0


def test_resume_empty_db(pipeline_env):
    """Resume mode with no pending records returns zero stats."""
    pipe = Pipeline(**pipeline_env)
    stats = pipe.run(resume=True)
    assert stats["scanned"] == 0


def test_resume_exception_isolation(pipeline_env):
    """Exception in one record should not stop others in resume mode."""
    pipe = Pipeline(**pipeline_env)
    _seed_record(pipe, "p1", ProcessingStatus.PENDING)
    _seed_record(pipe, "p2", ProcessingStatus.PENDING)

    call_count = 0
    def side_effect(record, stats):
        nonlocal call_count
        call_count += 1
        if record.file_id == "p1":
            raise RuntimeError("boom")

    with patch.object(pipe, "_process_single", side_effect=side_effect):
        stats = pipe.run(resume=True)

    assert stats["scanned"] == 2
    assert stats["failed"] == 1
    assert call_count == 2


def test_retry_exception_isolation(pipeline_env):
    """Exception in one record should not stop others in retry mode."""
    pipe = Pipeline(**pipeline_env)
    _seed_record(pipe, "f1", ProcessingStatus.FAILED, error_msg="err")
    _seed_record(pipe, "f2", ProcessingStatus.FAILED, error_msg="err")

    call_count = 0
    def side_effect(record, stats):
        nonlocal call_count
        call_count += 1
        if record.file_id == "f1":
            raise RuntimeError("boom")

    with patch.object(pipe, "_process_single", side_effect=side_effect):
        stats = pipe.run(retry_failed=True)

    assert stats["retried_failed"] == 2
    assert stats["failed"] == 1
    assert call_count == 2


def test_db_get_failed_records(pipeline_env):
    """get_failed_records returns only FAILED records."""
    pipe = Pipeline(**pipeline_env)
    _seed_record(pipe, "f1", ProcessingStatus.FAILED, error_msg="err")
    _seed_record(pipe, "f2", ProcessingStatus.FAILED, error_msg="err")
    _seed_record(pipe, "p1", ProcessingStatus.PENDING)

    failed = pipe.db.get_failed_records()
    assert len(failed) == 2
    assert all(r.status == ProcessingStatus.FAILED for r in failed)


def test_db_get_records_by_status(pipeline_env):
    """get_records_by_status filters correctly."""
    pipe = Pipeline(**pipeline_env)
    _seed_record(pipe, "f1", ProcessingStatus.FAILED, error_msg="err")
    _seed_record(pipe, "p1", ProcessingStatus.PENDING)

    failed = pipe.db.get_records_by_status(ProcessingStatus.FAILED)
    pending = pipe.db.get_records_by_status(ProcessingStatus.PENDING)
    assert len(failed) == 1
    assert len(pending) == 1


def test_db_get_all_records(pipeline_env):
    """get_all_records returns all records."""
    pipe = Pipeline(**pipeline_env)
    _seed_record(pipe, "f1", ProcessingStatus.FAILED, error_msg="err")
    _seed_record(pipe, "p1", ProcessingStatus.PENDING)

    all_recs = pipe.db.get_all_records()
    assert len(all_recs) == 2


def test_db_get_status_counts(pipeline_env):
    """get_status_counts returns correct counts."""
    pipe = Pipeline(**pipeline_env)
    _seed_record(pipe, "f1", ProcessingStatus.FAILED, error_msg="err")
    _seed_record(pipe, "f2", ProcessingStatus.FAILED, error_msg="err")
    _seed_record(pipe, "p1", ProcessingStatus.PENDING)

    counts = pipe.db.get_status_counts()
    assert counts["failed"] == 2
    assert counts["pending"] == 1


def test_pipeline_stats_has_new_fields():
    """PipelineStats should have skipped_completed and retried_failed fields."""
    stats = PipelineStats()
    assert stats.skipped_completed == 0
    assert stats.retried_failed == 0
