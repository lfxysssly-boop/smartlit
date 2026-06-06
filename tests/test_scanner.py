import pytest
from pathlib import Path
from smartlit.scanner import DocumentScanner


@pytest.fixture
def sample_dir(tmp_path):
    """Create a mock literature directory structure."""
    (tmp_path / "paper1.pdf").touch()
    (tmp_path / "paper2.pdf").touch()
    (tmp_path / "notes.txt").touch()          # non-target format
    (tmp_path / ".hidden.pdf").touch()        # hidden file
    sub = tmp_path / "subfolder"
    sub.mkdir()
    (sub / "deep_paper.pdf").touch()
    (sub / "image.png").touch()
    return tmp_path


def test_scan_finds_pdf_files(sample_dir):
    scanner = DocumentScanner(extensions=[".pdf"])
    results = scanner.scan(str(sample_dir))
    names = [r.name for r in results]
    assert "paper1.pdf" in names
    assert "paper2.pdf" in names
    assert "deep_paper.pdf" in names
    assert len(results) == 3


def test_scan_ignores_hidden_files(sample_dir):
    scanner = DocumentScanner(extensions=[".pdf"], ignore_patterns=[".*"])
    results = scanner.scan(str(sample_dir))
    names = [r.name for r in results]
    assert ".hidden.pdf" not in names


def test_scan_ignores_non_target_extensions(sample_dir):
    scanner = DocumentScanner(extensions=[".pdf"])
    results = scanner.scan(str(sample_dir))
    for r in results:
        assert r.suffix == ".pdf"


def test_scan_empty_directory(tmp_path):
    scanner = DocumentScanner()
    results = scanner.scan(str(tmp_path))
    assert results == []
