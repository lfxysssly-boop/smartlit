"""Tests for enhanced Obsidian integration (Task 22)."""
import pytest
from pathlib import Path

from smartlit.obsidian_output import ObsidianWriter
from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding


SAMPLE = ExtractedKnowledge(
    title="Test Enhanced Paper",
    authors=["Author A", "Author B"],
    year=2024,
    doi="10.1234/test",
    abstract_zh="Test abstract",
    key_findings=[KeyFinding(statement="Finding 1", evidence="Evidence 1", citations=[1])],
    methodology="Test method",
    limitations=["Limitation 1"],
    keywords=["test", "enhanced"],
    relevance_score=0.85,
)


@pytest.fixture
def writer(tmp_path):
    return ObsidianWriter(vault_path=str(tmp_path / "vault"))


@pytest.fixture
def writer_update(tmp_path):
    return ObsidianWriter(vault_path=str(tmp_path / "vault"), update_existing=True)


@pytest.fixture
def writer_template(tmp_path):
    tdir = tmp_path / "templates"
    tdir.mkdir()
    (tdir / "note.md.j2").write_text(
        "---\ntitle: {{ knowledge.title }}\ntype: literature\n---\n\n# {{ knowledge.title }}\n",
        encoding="utf-8",
    )
    return ObsidianWriter(vault_path=str(tmp_path / "vault"), template_dir=str(tdir))


def test_dataview_frontmatter_type(writer):
    path = writer.write(SAMPLE)
    content = path.read_text(encoding="utf-8")
    assert "type: literature" in content
    assert "status: completed" in content


def test_dataview_frontmatter_source_file(writer, tmp_path):
    source = tmp_path / "source.pdf"
    source.touch()
    path = writer.write(SAMPLE, source_path=source)
    content = path.read_text(encoding="utf-8")
    assert "source_file:" in content


def test_zotero_link(writer):
    path = writer.write(SAMPLE, zotero_key="ABC123XYZ")
    content = path.read_text(encoding="utf-8")
    assert "ABC123XYZ" in content
    assert "zotero:select" in content


def test_no_zotero_link_when_none(writer):
    path = writer.write(SAMPLE)
    content = path.read_text(encoding="utf-8")
    assert "zotero:select" not in content


def test_update_existing_appends(writer_update):
    path = writer_update.write(SAMPLE)
    content1 = path.read_text(encoding="utf-8")
    assert "Updated" not in content1

    path2 = writer_update.write(SAMPLE)
    content2 = path2.read_text(encoding="utf-8")
    assert "Updated" in content2
    assert path == path2


def test_update_existing_preserves_original(writer_update):
    path = writer_update.write(SAMPLE)
    original = path.read_text(encoding="utf-8")
    writer_update.write(SAMPLE)
    full = path.read_text(encoding="utf-8")
    assert full.startswith(original)


def test_jinja2_template_rendering(writer_template):
    path = writer_template.write(SAMPLE)
    content = path.read_text(encoding="utf-8")
    assert "Test Enhanced Paper" in content
    assert "type: literature" in content


def test_no_template_dir_fallback(tmp_path):
    writer = ObsidianWriter(vault_path=str(tmp_path / "vault"))
    path = writer.write(SAMPLE)
    content = path.read_text(encoding="utf-8")
    assert "Test Enhanced Paper" in content
    assert "作者" in content


def test_existing_tests_still_pass(tmp_path):
    """Verify the basic write behavior still works."""
    writer = ObsidianWriter(vault_path=str(tmp_path / "vault"))
    path = writer.write(SAMPLE)
    assert path.exists()
    assert path.suffix == ".md"
    content = path.read_text(encoding="utf-8")
    assert "Test Enhanced Paper" in content
    assert "摘要" in content
    assert "关键发现" in content
    assert "方法论" in content
    assert "局限性" in content
