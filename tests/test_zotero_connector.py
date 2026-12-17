"""Tests for Zotero database connector."""
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from smartlit.zotero_connector import (
    ZoteroConnector,
    ZoteroConnectorError,
    ZoteroDatabaseLockedError,
)


# -- Discovery tests -----------------------------------------------------

class TestDiscovery:
    @patch("smartlit.zotero_connector.Path.exists", return_value=True)
    def test_explicit_db_path_overrides_discovery(self, mock_exists):
        zc = ZoteroConnector(db_path="/custom/zotero.sqlite", auto_discover=True)
        result = zc.discover()
        assert result == Path("/custom/zotero.sqlite")

    @patch("smartlit.zotero_connector.Path.exists", return_value=False)
    def test_explicit_db_path_missing_returns_none(self, mock_exists):
        zc = ZoteroConnector(db_path="/nonexistent/zotero.sqlite", auto_discover=False)
        result = zc.discover()
        assert result is None

    @patch("smartlit.zotero_connector.Path.exists", return_value=False)
    def test_auto_discover_returns_none_when_not_found(self, mock_exists):
        zc = ZoteroConnector(auto_discover=True)
        result = zc.discover()
        assert result is None

    def test_auto_discover_disabled_returns_none(self):
        zc = ZoteroConnector(auto_discover=False)
        result = zc.discover()
        assert result is None

    @patch("smartlit.zotero_connector.platform.system", return_value="Windows")
    @patch.dict("os.environ", {"APPDATA": r"C:\Users\test\AppData\Roaming"})
    @patch("smartlit.zotero_connector.Path.exists", return_value=True)
    @patch("smartlit.zotero_connector.Path.glob")
    def test_windows_discovery(self, mock_glob, mock_exists, mock_sys):
        mock_glob.return_value = [Path(r"C:\Users\test\AppData\Roaming\Zotero\Zotero\Profiles\abc\zotero.sqlite")]
        zc = ZoteroConnector(auto_discover=True)
        result = zc.discover()
        assert result is not None


# -- Connection tests ----------------------------------------------------

class TestConnection:
    @patch("sqlite3.connect")
    @patch("smartlit.zotero_connector.Path.exists", return_value=True)
    def test_locked_database_raises_error(self, mock_exists, mock_connect):
        mock_connect.side_effect = sqlite3.OperationalError("database is locked")
        zc = ZoteroConnector(db_path="/some/db.sqlite")
        with pytest.raises(ZoteroDatabaseLockedError):
            zc._connect()

    @patch("smartlit.zotero_connector.Path.exists", return_value=False)
    def test_missing_database_raises_error(self, mock_exists):
        zc = ZoteroConnector(db_path="/nonexistent/db.sqlite")
        with pytest.raises(ZoteroConnectorError):
            zc._connect()

    def test_context_manager_closes(self):
        zc = ZoteroConnector(db_path="/some/db.sqlite")
        mock_conn = MagicMock()
        zc._connection = mock_conn
        with zc:
            pass
        mock_conn.close.assert_called_once()


# -- get_libraries tests -------------------------------------------------

class TestGetLibraries:
    def test_returns_libraries(self):
        zc = ZoteroConnector(db_path="/some/db.sqlite")
        conn = MagicMock()
        conn.row_factory = sqlite3.Row

        sample_cursor = MagicMock()
        sample_cursor.fetchone.return_value = {"libraryID": 1}

        distinct_cursor = MagicMock()
        distinct_cursor.fetchall.return_value = [{"libraryID": 1}]

        groups_cursor = MagicMock()
        groups_cursor.fetchall.return_value = []

        def _exec(sql, params=()):
            if "SELECT DISTINCT libraryID FROM items LIMIT" in sql:
                return sample_cursor
            elif "SELECT DISTINCT libraryID FROM items ORDER" in sql:
                return distinct_cursor
            elif "groups" in sql:
                return groups_cursor
            mc = MagicMock()
            mc.fetchall.return_value = []
            mc.fetchone.return_value = None
            return mc

        conn.execute.side_effect = _exec
        zc._connection = conn
        result = zc.get_libraries()
        assert len(result) == 1
        assert result[0]["library_id"] == "1"
        assert result[0]["name"] == "Personal Library"

    def test_empty_libraries_no_libraryid_column(self):
        zc = ZoteroConnector(db_path="/some/db.sqlite")
        conn = MagicMock()
        conn.row_factory = sqlite3.Row
        conn.execute.return_value.fetchone.return_value = None
        zc._connection = conn
        result = zc.get_libraries()
        assert len(result) == 1
        assert result[0]["library_id"] == "1"


# -- get_papers tests ----------------------------------------------------

class TestGetPapers:
    def test_returns_empty_when_no_papers(self):
        zc = ZoteroConnector(db_path="/some/db.sqlite")
        conn = MagicMock()
        conn.row_factory = sqlite3.Row
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []
        conn.execute.return_value = mock_cursor
        zc._connection = conn
        zc._field_map = {}
        zc._item_types = {1: "journalArticle"}
        result = zc.get_papers()
        assert result == []

    def test_returns_paper_with_metadata(self):
        zc = ZoteroConnector(db_path="/some/db.sqlite")
        conn = MagicMock()
        conn.row_factory = sqlite3.Row

        item_data = {"itemID": 1, "itemTypeID": 1, "key": "ABC123", "dateAdded": "2024-01-01"}
        item_row = MagicMock()
        item_row.__getitem__ = lambda self, k: item_data[k]

        def _exec(sql, params=()):
            mc = MagicMock()
            # Order matters: check more specific patterns first
            if "FROM itemDataValues" in sql:
                mc.fetchall.return_value = [
                    {"valueID": 1, "value": "Test Paper Title"},
                    {"valueID": 2, "value": "2024-06-15"},
                ]
            elif "FROM itemData" in sql:
                mc.fetchall.return_value = [
                    {"itemID": 1, "fieldID": 1, "valueID": 1},
                    {"itemID": 1, "fieldID": 2, "valueID": 2},
                ]
            elif "FROM fields" in sql:
                mc.fetchall.return_value = [{"fieldID": 1, "fieldName": "title"}, {"fieldID": 2, "fieldName": "date"}]
            elif "FROM itemTypes" in sql:
                mc.fetchall.return_value = [{"itemTypeID": 1, "typeName": "journalArticle"}, {"itemTypeID": 2, "typeName": "attachment"}]
            elif "FROM items" in sql and "libraryID" not in sql:
                mc.fetchall.return_value = [item_row]
            elif "FROM itemCreators" in sql or ("itemCreators" in sql and "creators" in sql):
                mc.fetchall.return_value = [{"itemID": 1, "firstName": "John", "lastName": "Doe", "name": None}]
            elif "itemAttachments" in sql:
                mc.fetchall.return_value = []
            else:
                mc.fetchall.return_value = []
            mc.fetchone.return_value = None
            return mc

        conn.execute.side_effect = _exec
        zc._connection = conn

        result = zc.get_papers()
        assert len(result) == 1
        assert result[0]["title"] == "Test Paper Title"
        assert result[0]["authors"] == ["Doe, John"]
        assert result[0]["year"] == "2024"
        assert result[0]["key"] == "ABC123"


# -- export_bibtex tests -------------------------------------------------

class TestExportBibtex:
    def test_export_creates_bibtex(self, tmp_path):
        zc = ZoteroConnector(db_path="/some/db.sqlite")
        zc.get_papers = MagicMock(return_value=[{
            "item_id": 1, "key": "ABC", "title": "Test", "year": "2024",
            "doi": "10.1234/test", "authors": ["Author A"],
            "item_type": "journalArticle", "pdf_path": None,
            "date_added": "2024-01-01", "library_id": "1",
        }])
        out = tmp_path / "test.bib"
        result = zc.export_bibtex(output_path=out)
        assert result == out
        content = out.read_text(encoding="utf-8")
        assert "@article{ABC" in content
        assert "Test" in content

    def test_export_returns_none_when_no_papers(self):
        zc = ZoteroConnector(db_path="/some/db.sqlite")
        zc.get_papers = MagicMock(return_value=[])
        result = zc.export_bibtex()
        assert result is None


# -- Manual instructions test --------------------------------------------

class TestManualInstructions:
    def test_instructions_provided(self):
        zc = ZoteroConnector()
        instructions = zc.get_manual_export_instructions()
        assert "BibTeX" in instructions
        assert "Zotero" in instructions


# -- Attachment path resolution ------------------------------------------

class TestAttachmentResolution:
    def test_storage_path_resolved(self):
        zc = ZoteroConnector(db_path="/some/db.sqlite", storage_path="/zotero/storage")
        conn = MagicMock()
        with patch.object(Path, "exists", return_value=True):
            result = zc._resolve_attachment_path("storage:test.pdf", "ABC123", conn)
            assert result == Path("/zotero/storage/storage/ABC123/test.pdf")

    def test_absolute_path_returned_when_exists(self, tmp_path):
        paper = tmp_path / "Paper with spaces.pdf"
        paper.write_bytes(b"%PDF-1.4")
        assert paper.is_absolute()
        zc = ZoteroConnector(auto_discover=False)
        conn = MagicMock()
        assert zc._resolve_attachment_path(str(paper), "KEY", conn) == paper
        conn.execute.assert_not_called()

    def test_absolute_path_returns_none_when_missing(self, tmp_path):
        paper = tmp_path / "missing.pdf"
        assert paper.is_absolute()
        zc = ZoteroConnector(auto_discover=False)
        conn = MagicMock()
        assert zc._resolve_attachment_path(str(paper), "KEY", conn) is None
        conn.execute.assert_not_called()

    def test_empty_path_returns_none(self):
        zc = ZoteroConnector(db_path="/some/db.sqlite")
        conn = MagicMock()
        result = zc._resolve_attachment_path("", "KEY", conn)
        assert result is None


# -- BibTeX formatting ---------------------------------------------------

class TestBibtexFormatting:
    def test_article_format(self):
        paper = {
            "item_id": 1, "key": "ABC", "title": "My Paper",
            "year": "2024", "doi": None, "authors": ["A Author", "B Author"],
            "item_type": "journalArticle", "pdf_path": None,
            "date_added": "", "library_id": "1",
        }
        entry = ZoteroConnector._paper_to_bibtex(paper)
        assert "@article{ABC" in entry
        assert "A Author and B Author" in entry

    def test_unknown_type_uses_misc(self):
        paper = {
            "item_id": 1, "key": "XYZ", "title": "Stuff",
            "year": None, "doi": None, "authors": [],
            "item_type": "somethingWeird", "pdf_path": None,
            "date_added": "", "library_id": "1",
        }
        entry = ZoteroConnector._paper_to_bibtex(paper)
        assert "@misc{XYZ" in entry


# -- Config integration --------------------------------------------------

class TestConfigIntegration:
    def test_zotero_config_defaults(self):
        from smartlit.config import ZoteroConfig
        cfg = ZoteroConfig()
        assert cfg.enabled is False
        assert cfg.auto_discover is True

    def test_smartlit_config_has_zotero(self):
        from smartlit.config import SmartLitConfig
        cfg = SmartLitConfig()
        assert hasattr(cfg, "zotero")
        assert cfg.zotero.enabled is False
