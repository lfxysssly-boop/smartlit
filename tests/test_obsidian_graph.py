"""Tests for Phase 3 T3.3: Obsidian knowledge graph enhancement."""
import os
import tempfile
from pathlib import Path

import pytest

from smartlit.obsidian_output import ObsidianWriter
from smartlit.models import LiteratureRecord


@pytest.fixture
def tmp_vault(tmp_path):
    """Create a temporary vault directory."""
    vault = tmp_path / "vault"
    vault.mkdir()
    return str(vault)


@pytest.fixture
def sample_records(tmp_path):
    """Create sample LiteratureRecord objects."""
    return [
        LiteratureRecord(
            file_id="r1", original_path=tmp_path / "a.pdf", file_hash="h1",
            title="Machine Learning in Healthcare", authors=["Alice", "Bob"],
            year=2023, category="medical", research_tags=["ML", "healthcare"],
        ),
        LiteratureRecord(
            file_id="r2", original_path=tmp_path / "b.pdf", file_hash="h2",
            title="Deep Learning for NLP", authors=["Alice", "Charlie"],
            year=2024, category="science", research_tags=["DL", "NLP"],
        ),
        LiteratureRecord(
            file_id="r3", original_path=tmp_path / "c.pdf", file_hash="h3",
            title="Economics of AI", authors=["Bob"],
            year=2023, category="economics", research_tags=["AI", "economics"],
        ),
    ]


class TestObsidianGraphGeneration:
    def test_write_author_page(self, tmp_vault, tmp_path):
        writer = ObsidianWriter(vault_path=tmp_vault)
        records = [
            LiteratureRecord(
                file_id="a1", original_path=tmp_path / "x.pdf", file_hash="hx",
                title="Paper One", year=2023,
            ),
        ]
        path = writer.write_author_page("Alice", records)
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        assert "Alice" in content
        assert "Paper One" in content

    def test_write_topic_page(self, tmp_vault, tmp_path):
        writer = ObsidianWriter(vault_path=tmp_vault)
        records = [
            LiteratureRecord(
                file_id="t1", original_path=tmp_path / "y.pdf", file_hash="hy",
                title="NLP Research", year=2024,
            ),
        ]
        path = writer.write_topic_page("NLP", records)
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        assert "NLP" in content
        assert "NLP Research" in content

    def test_write_journal_page(self, tmp_vault, tmp_path):
        writer = ObsidianWriter(vault_path=tmp_vault)
        records = [
            LiteratureRecord(
                file_id="j1", original_path=tmp_path / "z.pdf", file_hash="hz",
                title="Nature Paper", year=2023,
            ),
        ]
        path = writer.write_journal_page("Nature", records)
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        assert "Nature" in content

    def test_write_year_page(self, tmp_vault, tmp_path):
        writer = ObsidianWriter(vault_path=tmp_vault)
        records = [
            LiteratureRecord(
                file_id="y1", original_path=tmp_path / "w.pdf", file_hash="hw",
                title="2023 Study", year=2023,
            ),
        ]
        path = writer.write_year_page(2023, records)
        assert path.exists()
        content = path.read_text(encoding="utf-8")
        assert "2023" in content

    def test_build_graph_generates_all_types(self, tmp_vault, sample_records):
        writer = ObsidianWriter(vault_path=tmp_vault)
        generated = writer.build_graph(sample_records)
        assert len(generated["authors"]) > 0
        assert len(generated["topics"]) > 0
        assert len(generated["years"]) > 0
        assert len(generated["moc"]) == 1

    def test_build_graph_moc_contains_authors(self, tmp_vault, sample_records):
        writer = ObsidianWriter(vault_path=tmp_vault)
        generated = writer.build_graph(sample_records)
        moc_path = generated["moc"][0]
        content = moc_path.read_text(encoding="utf-8")
        assert "Alice" in content
        assert "Bob" in content

    def test_build_graph_creates_folders(self, tmp_vault, sample_records):
        writer = ObsidianWriter(
            vault_path=tmp_vault,
            author_folder="authors",
            topic_folder="topics",
            year_folder="years",
        )
        writer.build_graph(sample_records)
        assert (Path(tmp_vault) / "authors").is_dir()
        assert (Path(tmp_vault) / "topics").is_dir()
        assert (Path(tmp_vault) / "years").is_dir()

    def test_build_graph_empty_records(self, tmp_vault):
        writer = ObsidianWriter(vault_path=tmp_vault)
        generated = writer.build_graph([])
        assert generated["authors"] == []
        assert generated["topics"] == []
        assert len(generated["moc"]) == 1  # MOC still generated

    def test_build_graph_respects_config_flags(self, tmp_vault, sample_records):
        writer = ObsidianWriter(
            vault_path=tmp_vault,
            generate_author_pages=False,
            generate_topic_pages=True,
            generate_journal_pages=False,
            generate_year_pages=False,
            generate_moc=False,
        )
        generated = writer.build_graph(sample_records)
        assert generated["authors"] == []
        assert len(generated["topics"]) > 0
        assert generated["journals"] == []
        assert generated["years"] == []
        assert generated["moc"] == []

    def test_custom_folders(self, tmp_vault, sample_records):
        writer = ObsidianWriter(
            vault_path=tmp_vault,
            author_folder="custom_authors",
            topic_folder="custom_topics",
        )
        writer.build_graph(sample_records)
        assert (Path(tmp_vault) / "custom_authors").is_dir()
        assert (Path(tmp_vault) / "custom_topics").is_dir()
