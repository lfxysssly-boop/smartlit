"""Tests for P1.3: Obsidian aggregation page incremental update."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from smartlit.obsidian_output import ObsidianWriter


def _make_record(title, authors=None, tags=None, journal=None, year=None):
    return SimpleNamespace(
        title=title,
        authors=authors or [],
        research_tags=tags or [],
        journal=journal,
        year=year,
    )


class TestBuildGraphIncremental:
    """Verify build_graph_incremental only updates affected pages."""

    def _make_writer(self, vault_dir: Path) -> ObsidianWriter:
        vault_dir.mkdir(parents=True, exist_ok=True)
        return ObsidianWriter(
            vault_path=str(vault_dir),
            output_folder="notes",
            generate_author_pages=True,
            generate_topic_pages=True,
            generate_journal_pages=True,
            generate_year_pages=True,
            generate_moc=True,
        )

    def test_empty_changed_returns_empty(self, tmp_path) -> None:
        """No changed records should return empty generated dict."""
        writer = self._make_writer(tmp_path / "vault")
        result = writer.build_graph_incremental([], [])
        assert all(len(v) == 0 for v in result.values())

    def test_incremental_generates_affected_pages(self, tmp_path) -> None:
        """Only pages related to changed records should be generated."""
        writer = self._make_writer(tmp_path / "vault")
        records = [
            _make_record("Paper A", authors=["Author1"], tags=["AI"], year=2024),
            _make_record("Paper B", authors=["Author2"], tags=["ML"], year=2023),
        ]
        changed = [records[0]]  # Only Paper A changed
        result = writer.build_graph_incremental(records, changed)
        assert len(result["authors"]) == 1
        assert len(result["topics"]) == 1
        assert len(result["years"]) == 1
        assert len(result["moc"]) == 1

    def test_incremental_moc_always_rebuilt(self, tmp_path) -> None:
        """MOC should always be fully rebuilt in incremental mode."""
        writer = self._make_writer(tmp_path / "vault")
        records = [
            _make_record("Paper A", authors=["Author1"], year=2024),
            _make_record("Paper B", authors=["Author2"], year=2023),
        ]
        changed = [records[0]]
        result = writer.build_graph_incremental(records, changed)
        assert len(result["moc"]) == 1
        moc_path = result["moc"][0]
        content = moc_path.read_text(encoding="utf-8")
        assert "Author1" in content
        assert "Author2" in content

    def test_incremental_vs_full_same_result(self, tmp_path) -> None:
        """When all records changed, incremental should produce same pages as full build."""
        records = [
            _make_record("Paper A", authors=["Author1"], tags=["AI"], year=2024),
            _make_record("Paper B", authors=["Author2"], tags=["ML"], year=2023),
        ]
        writer1 = self._make_writer(tmp_path / "full")
        full_result = writer1.build_graph(records)
        writer2 = self._make_writer(tmp_path / "incr")
        incr_result = writer2.build_graph_incremental(records, records)
        assert len(incr_result["authors"]) == len(full_result["authors"])
        assert len(incr_result["topics"]) == len(full_result["topics"])
        assert len(incr_result["years"]) == len(full_result["years"])
        assert len(incr_result["moc"]) == 1

    def test_incremental_journal_page(self, tmp_path) -> None:
        """Journal pages should be updated only for changed records."""
        writer = self._make_writer(tmp_path / "vault")
        records = [
            _make_record("Paper A", journal="Nature", year=2024),
            _make_record("Paper B", journal="Science", year=2023),
        ]
        changed = [records[0]]
        result = writer.build_graph_incremental(records, changed)
        assert len(result["journals"]) == 1