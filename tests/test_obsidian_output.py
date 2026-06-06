"""Tests for ObsidianWriter – Task 7."""
import pytest
from pathlib import Path

from smartlit.obsidian_output import ObsidianWriter
from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding


@pytest.fixture
def sample_knowledge():
    return ExtractedKnowledge(
        title="Deep Learning for Medical Imaging",
        authors=["Smith, J.", "Johnson, A."],
        year=2024,
        doi="10.1234/example",
        abstract_zh="本研究探讨了深度学习在医学影像中的应用。",
        key_findings=[
            KeyFinding(statement="CNN准确率达95%", evidence="Table 1数据", citations=[1, 2])
        ],
        methodology="CNN架构训练",
        limitations=["样本量有限"],
        keywords=["深度学习", "医学影像"],
        relevance_score=0.85,
    )


def test_writer_creates_note(tmp_path, sample_knowledge):
    writer = ObsidianWriter(vault_path=str(tmp_path), output_folder="文献笔记")
    note_path = writer.write(sample_knowledge)
    assert note_path.exists()
    content = note_path.read_text(encoding="utf-8")
    assert "Deep Learning for Medical Imaging" in content
    assert "Smith, J." in content


def test_writer_includes_frontmatter(tmp_path, sample_knowledge):
    writer = ObsidianWriter(vault_path=str(tmp_path), output_folder="文献笔记")
    note_path = writer.write(sample_knowledge)
    content = note_path.read_text(encoding="utf-8")
    assert content.startswith("---")
    assert "title:" in content


def test_writer_uses_wiki_links(tmp_path, sample_knowledge):
    writer = ObsidianWriter(vault_path=str(tmp_path), output_folder="文献笔记", link_style="wiki")
    note_path = writer.write(sample_knowledge, source_path=Path("/fake/paper.pdf"))
    content = note_path.read_text(encoding="utf-8")
    assert "[[" in content


def test_writer_sanitizes_filename(tmp_path, sample_knowledge):
    sample_knowledge.title = 'A/B Test: "Results" (2024)'
    writer = ObsidianWriter(vault_path=str(tmp_path), output_folder="文献笔记")
    note_path = writer.write(sample_knowledge)
    assert note_path.exists()
    assert "/" not in note_path.name
