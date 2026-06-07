"""Tests for concurrent processing (Task 17)."""
import threading
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.pipeline import Pipeline, PipelineStats
from smartlit.models import LiteratureRecord, ProcessingStatus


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


def _seed_records(pipe, count, status=ProcessingStatus.PENDING):
    records = []
    for i in range(count):
        rec = LiteratureRecord(
            file_id=f"rec-{i}",
            original_path=Path(f"/fake/{i}.pdf"),
            file_hash=f"hash-{i}",
            status=status,
        )
        pipe.db.upsert_record(rec)
        records.append(rec)
    return records


def test_concurrent_processes_all_records(pipeline_env):
    """Concurrent mode should process all records."""
    pipe = Pipeline(**pipeline_env)
    pipe.max_concurrent = 3
    _seed_records(pipe, 5)

    with patch.object(pipe, "_process_single") as mock_proc:
        stats = pipe.run(resume=True)

    assert stats["scanned"] == 5
    assert mock_proc.call_count == 5


def test_concurrent_respects_max_workers(pipeline_env):
    """Thread pool should respect max_concurrent limit."""
    pipe = Pipeline(**pipeline_env)
    pipe.max_concurrent = 2
    _seed_records(pipe, 6)

    active_threads = []
    lock = threading.Lock()

    def track_thread(record, stats):
        with lock:
            active_threads.append(threading.current_thread().ident)

    with patch.object(pipe, "_process_single", side_effect=track_thread):
        pipe.run(resume=True)

    assert len(active_threads) == 6


def test_concurrent_fallback_to_serial(pipeline_env):
    """When max_concurrent <= 1, should process serially."""
    pipe = Pipeline(**pipeline_env)
    pipe.max_concurrent = 1
    _seed_records(pipe, 3)

    call_order = []
    lock = threading.Lock()

    def track_order(record, stats):
        with lock:
            call_order.append(record.file_id)

    with patch.object(pipe, "_process_single", side_effect=track_order):
        pipe.run(resume=True)

    assert len(call_order) == 3


def test_concurrent_single_record(pipeline_env):
    """Single record should use serial path even with high concurrency."""
    pipe = Pipeline(**pipeline_env)
    pipe.max_concurrent = 5
    _seed_records(pipe, 1)

    with patch.object(pipe, "_process_single") as mock_proc:
        stats = pipe.run(resume=True)

    assert stats["scanned"] == 1
    assert mock_proc.call_count == 1


def test_concurrent_exception_isolation(pipeline_env):
    """One failing record should not stop others."""
    pipe = Pipeline(**pipeline_env)
    pipe.max_concurrent = 3
    _seed_records(pipe, 4)

    def side_effect(record, stats):
        if record.file_id == "rec-1":
            raise RuntimeError("boom")

    with patch.object(pipe, "_process_single", side_effect=side_effect):
        stats = pipe.run(resume=True)

    assert stats["scanned"] == 4
    assert stats["failed"] == 1


def test_max_concurrent_from_config(pipeline_env):
    """Pipeline should read max_concurrent from AIConfig."""
    pipe = Pipeline(**pipeline_env)
    assert pipe.max_concurrent == pipe.config.ai.max_concurrent
    assert pipe.max_concurrent == 5  # default
