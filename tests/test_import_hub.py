"""Tests for smartlit.import_hub (Phase 2.2 T2.7)."""
from __future__ import annotations

import csv
import textwrap
from pathlib import Path

import pytest

from smartlit.config import ImportHubConfig
from smartlit.import_hub import ImportHub, ImportStats, IMPORT_GUIDES
from smartlit.importers import ImportedRecord


@pytest.fixture
def import_dir(tmp_path):
    d = tmp_path / "imports"
    d.mkdir()
    return d


@pytest.fixture
def hub(import_dir):
    cfg = ImportHubConfig(import_dir=str(import_dir), enabled=True)
    return ImportHub(config=cfg)


@pytest.fixture
def ris_in_dir(import_dir):
    content = textwrap.dedent("""\
        TY  - JOUR
        TI  - Test Paper
        AU  - Author, Test
        PY  - 2024
        ER  -
    """)
    p = import_dir / "test.ris"
    p.write_text(content, encoding="utf-8")
    return p


@pytest.fixture
def bib_in_dir(import_dir):
    content = textwrap.dedent("""\
        @article{test2024,
            author = {Author, Test},
            title = {Another Paper},
            year = {2024},
        }
    """)
    p = import_dir / "test.bib"
    p.write_text(content, encoding="utf-8")
    return p


@pytest.fixture
def csv_in_dir(import_dir):
    p = import_dir / "test.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["title", "authors", "year"])
        writer.writerow(["CSV Paper", "A, B", "2023"])
    return p


class TestImportStats:
    def test_defaults(self):
        stats = ImportStats()
        assert stats.files_scanned == 0
        assert stats.files_imported == 0
        assert stats.records_imported == 0

    def test_to_dict(self):
        stats = ImportStats()
        stats.files_scanned = 5
        stats.files_imported = 3
        stats.records_imported = 10
        d = stats.to_dict()
        assert d["files_scanned"] == 5
        assert d["records_imported"] == 10


class TestImportHub:
    def test_init_default_config(self):
        cfg = ImportHubConfig()
        hub = ImportHub(config=cfg)
        assert hub.config.enabled is True

    def test_scan_empty_dir(self, hub):
        records = hub.scan_and_import()
        assert records == []
        assert hub.stats.files_scanned == 0

    def test_scan_with_ris(self, hub, ris_in_dir):
        records = hub.scan_and_import()
        assert len(records) == 1
        assert records[0].title == "Test Paper"
        assert hub.stats.files_imported == 1
        assert hub.stats.records_imported == 1

    def test_scan_with_multiple_formats(self, hub, ris_in_dir, bib_in_dir, csv_in_dir):
        records = hub.scan_and_import()
        assert len(records) == 3
        assert hub.stats.files_scanned == 3
        assert hub.stats.files_imported == 3
        assert hub.stats.records_imported == 3

    def test_scan_with_unsupported_file(self, hub, import_dir):
        # Add an unsupported file
        (import_dir / "test.pdf").write_bytes(b"%PDF-1.4")
        (import_dir / "test.ris").write_text(
            "TY  - JOUR\nTI  - Test\nER  -\n", encoding="utf-8"
        )
        records = hub.scan_and_import()
        assert len(records) == 1
        assert hub.stats.skipped_unsupported == 1

    def test_scan_nonexistent_dir(self, tmp_path):
        cfg = ImportHubConfig(import_dir=str(tmp_path / "nonexistent"))
        hub = ImportHub(config=cfg)
        records = hub.scan_and_import()
        assert records == []

    def test_import_single(self, hub, ris_in_dir):
        records = hub.import_single(ris_in_dir)
        assert len(records) == 1
        assert hub.stats.files_imported == 1

    def test_import_single_unknown_format(self, hub, import_dir):
        f = import_dir / "test.xyz"
        f.write_text("data", encoding="utf-8")
        records = hub.import_single(f)
        assert records == []
        assert hub.stats.skipped_unsupported == 1

    def test_import_single_nonexistent(self, hub):
        records = hub.import_single(Path("nonexistent.ris"))
        assert records == []

    def test_get_stats(self, hub, ris_in_dir):
        hub.scan_and_import()
        stats = hub.get_stats()
        assert stats.files_imported == 1
        assert ".ris" in stats.format_counts


class TestImportGuides:
    def test_get_guide_mendeley(self):
        guide = ImportHub.get_guide("mendeley")
        assert guide is not None
        assert "Mendeley" in guide["name"]

    def test_get_guide_endnote(self):
        guide = ImportHub.get_guide("endnote")
        assert guide is not None
        assert "EndNote" in guide["name"]

    def test_get_guide_wanfang(self):
        guide = ImportHub.get_guide("wanfang")
        assert guide is not None
        assert "wanfangdata" in guide["steps"]

    def test_get_guide_weipu(self):
        guide = ImportHub.get_guide("weipu")
        assert guide is not None
        assert "cqvip" in guide["steps"]

    def test_get_guide_unknown(self):
        assert ImportHub.get_guide("unknown") is None

    def test_list_guides(self):
        guides = ImportHub.list_guides()
        assert "mendeley" in guides
        assert "endnote" in guides
        assert "wanfang" in guides
        assert "weipu" in guides
        assert "noteexpress" in guides
        assert "zotero" in guides
