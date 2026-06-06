"""Tests for the SQLite state database."""

from datetime import datetime
from pathlib import Path

import pytest

from smartlit.db import Database
from smartlit.models import LiteratureRecord, ProcessingStatus


@pytest.fixture
def db(tmp_path):
    """Create a temporary database for testing."""
    db_path = tmp_path / "test.db"
    database = Database(db_path=str(db_path))
    yield database
    database.close()


def _make_record(**kwargs) -> LiteratureRecord:
    """Helper to create a LiteratureRecord with defaults."""
    defaults = {
        "file_id": "test-001",
        "original_path": Path("/papers/test.pdf"),
        "file_hash": "abc123hash",
        "title": "Test Paper",
        "authors": ["Author One", "Author Two"],
        "year": 2024,
        "doi": "10.1234/test",
        "status": ProcessingStatus.PENDING,
        "created_at": datetime(2024, 1, 1),
        "updated_at": datetime(2024, 1, 1),
    }
    defaults.update(kwargs)
    return LiteratureRecord(**defaults)


class TestDatabase:
    """Tests for Database class."""

    def test_insert_and_get_record(self, db):
        """Insert a LiteratureRecord, retrieve it, verify file_id and status."""
        record = _make_record()
        db.upsert_record(record)
        retrieved = db.get_record("test-001")

        assert retrieved is not None
        assert retrieved.file_id == "test-001"
        assert retrieved.status == ProcessingStatus.PENDING

    def test_update_status(self, db):
        """Insert record, update status to PARSING, verify change."""
        record = _make_record()
        db.upsert_record(record)
        db.update_status("test-001", ProcessingStatus.PARSING)

        retrieved = db.get_record("test-001")
        assert retrieved.status == ProcessingStatus.PARSING

    def test_get_pending_records(self, db):
        """Insert 3 pending + 1 completed, verify get_pending returns exactly 3."""
        for i in range(3):
            record = _make_record(
                file_id=f"pending-{i}",
                file_hash=f"hash-pending-{i}",
                original_path=Path(f"/papers/pending-{i}.pdf"),
                status=ProcessingStatus.PENDING,
            )
            db.upsert_record(record)

        completed = _make_record(
            file_id="completed-1",
            file_hash="hash-completed-1",
            original_path=Path("/papers/completed.pdf"),
            status=ProcessingStatus.COMPLETED,
        )
        db.upsert_record(completed)

        pending = db.get_pending_records()
        assert len(pending) == 3
        for r in pending:
            assert r.status == ProcessingStatus.PENDING

    def test_get_by_hash(self, db):
        """Insert record, verify exists_by_hash for existing and nonexistent."""
        record = _make_record()
        db.upsert_record(record)

        assert db.exists_by_hash("abc123hash") is True
        assert db.exists_by_hash("nonexistent") is False
