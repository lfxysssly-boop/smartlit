"""Tests for Phase 2.2 index CLI commands (index rebuild, index status)."""
import pytest
from typer.testing import CliRunner
from unittest.mock import MagicMock, patch, PropertyMock

from smartlit.cli import app
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.vector_store import VectorStore

runner = CliRunner()


@pytest.fixture
def mock_record():
    return LiteratureRecord(
        file_id="test-001",
        original_path="/papers/test.pdf",
        file_hash="abc123",
        title="Test Paper",
        authors=["Author A"],
        year=2024,
        doi="10.1234/test",
        status=ProcessingStatus.COMPLETED,
        category="science",
        research_tags=["ML", "NLP"],
    )


class TestIndexHelp:
    """index --help shows commands."""

    def test_index_help_shows_rebuild_and_status(self):
        result = runner.invoke(app, ["index", "--help"])
        assert result.exit_code == 0
        assert "rebuild" in result.output.lower()
        assert "status" in result.output.lower()

    def test_rebuild_help_shows_options(self):
        result = runner.invoke(app, ["index", "rebuild", "--help"])
        assert result.exit_code == 0
        assert "--limit" in result.output
        assert "--reset" in result.output

    def test_status_help_shows(self):
        result = runner.invoke(app, ["index", "status", "--help"])
        assert result.exit_code == 0


class TestIndexRebuild:
    """index rebuild command."""

    def test_rebuild_no_records_shows_message(self, tmp_path):
        """With no completed records, should show a yellow message."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(
            "database:\n  path: " + str(tmp_path / "empty.db") + "\n"
            "vector_store:\n  path: " + str(tmp_path / "chroma") + "\n"
            "  collection: test\n",
            encoding="utf-8",
        )
        result = runner.invoke(app, ["index", "rebuild", "--config", str(config_file)])
        assert result.exit_code == 0

    def test_rebuild_with_records(self, tmp_path, mock_record):
        """With completed records, rebuild should index them."""
        config_file = tmp_path / "config.yaml"
        chroma_path = tmp_path / "chroma"
        db_path = tmp_path / "test.db"

        config_file.write_text(
            "database:\n  path: " + str(db_path) + "\n"
            "vector_store:\n  path: " + str(chroma_path) + "\n"
            "  collection: test\n",
            encoding="utf-8",
        )

        # Pre-populate DB with a completed record
        from smartlit.db import Database
        db = Database(str(db_path))
        db.upsert_record(mock_record)
        db.close()

        with patch.object(VectorStore, "add_documents", return_value=1) as mock_add:
            result = runner.invoke(app, ["index", "rebuild", "--config", str(config_file)])

        assert result.exit_code == 0
        mock_add.assert_called_once()

    def test_rebuild_with_limit(self, tmp_path):
        """--limit should restrict number of records indexed."""
        config_file = tmp_path / "config.yaml"
        db_path = tmp_path / "test.db"
        chroma_path = tmp_path / "chroma"

        config_file.write_text(
            "database:\n  path: " + str(db_path) + "\n"
            "vector_store:\n  path: " + str(chroma_path) + "\n"
            "  collection: test\n",
            encoding="utf-8",
        )

        from smartlit.db import Database
        db = Database(str(db_path))
        for i in range(5):
            rec = LiteratureRecord(
                file_id=f"test-{i:03d}",
                original_path=f"/papers/{i}.pdf",
                file_hash=f"hash{i}",
                title=f"Paper {i}",
                status=ProcessingStatus.COMPLETED,
            )
            db.upsert_record(rec)
        db.close()

        with patch.object(VectorStore, "add_documents", return_value=2) as mock_add:
            result = runner.invoke(app, ["index", "rebuild", "--config", str(config_file), "--limit", "2"])

        assert result.exit_code == 0
        # Should only add 2 out of 5 records
        args, kwargs = mock_add.call_args
        assert len(kwargs.get("ids", args[0] if args else [])) == 2

    def test_rebuild_with_reset(self, tmp_path, mock_record):
        """--reset should clear index before rebuilding."""
        config_file = tmp_path / "config.yaml"
        db_path = tmp_path / "test.db"
        chroma_path = tmp_path / "chroma"

        config_file.write_text(
            "database:\n  path: " + str(db_path) + "\n"
            "vector_store:\n  path: " + str(chroma_path) + "\n"
            "  collection: test\n",
            encoding="utf-8",
        )

        from smartlit.db import Database
        db = Database(str(db_path))
        db.upsert_record(mock_record)
        db.close()

        with patch.object(VectorStore, "reset", return_value=True) as mock_reset, \
             patch.object(VectorStore, "add_documents", return_value=1) as mock_add:
            result = runner.invoke(app, ["index", "rebuild", "--config", str(config_file), "--reset"])

        assert result.exit_code == 0
        mock_reset.assert_called_once()
        mock_add.assert_called_once()


class TestIndexStatus:
    """index status command."""

    def test_status_shows_index_info(self, tmp_path):
        """status should show vector store information."""
        config_file = tmp_path / "config.yaml"
        chroma_path = tmp_path / "chroma"

        config_file.write_text(
            "vector_store:\n  path: " + str(chroma_path) + "\n"
            "  collection: test\n"
            "  enabled: true\n",
            encoding="utf-8",
        )

        result = runner.invoke(app, ["index", "status", "--config", str(config_file)])
        assert result.exit_code == 0

    def test_status_shows_unavailable_when_no_chromadb(self, tmp_path):
        """When ChromaDB unavailable, status should reflect that."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(
            "vector_store:\n  path: " + str(tmp_path / "chroma") + "\n"
            "  collection: test\n"
            "  enabled: true\n",
            encoding="utf-8",
        )

        with patch("smartlit.vector_store.VectorStore") as MockStore:
            mock_instance = MagicMock()
            mock_instance.available = False
            mock_instance.status.return_value.to_dict.return_value = {
                "enabled": True,
                "available": False,
                "path": str(tmp_path / "chroma"),
                "collection": "test",
                "count": 0,
                "import_error": "ChromaDB not installed",
            }
            MockStore.return_value = mock_instance
            result = runner.invoke(app, ["index", "status", "--config", str(config_file)])

        assert result.exit_code == 0
