"""Tests for the PromptManager (Task 19)."""
import pytest
from pathlib import Path
from smartlit.prompt_manager import PromptManager


@pytest.fixture
def template_dir(tmp_path):
    """Create a temporary template directory with sample templates."""
    tdir = tmp_path / "templates"
    tdir.mkdir()
    (tdir / "default.yaml").write_text(
        "name: default\n"
        "description: Default template\n"
        "system_prompt: 'You are an analyst for {title}'\n"
        "user_prompt_template: 'Extract from: Title={title} Authors={authors} Year={year}'\n",
        encoding="utf-8",
    )
    (tdir / "medical.yaml").write_text(
        "name: medical\n"
        "description: Medical template\n"
        "system_prompt: 'You are a medical analyst'\n"
        "user_prompt_template: 'Medical extraction: {title} by {authors}'\n",
        encoding="utf-8",
    )
    return tdir


def test_load_templates(template_dir):
    pm = PromptManager(template_dir=template_dir)
    templates = pm.list_templates()
    names = [t["name"] for t in templates]
    assert "default" in names
    assert "medical" in names


def test_template_descriptions(template_dir):
    pm = PromptManager(template_dir=template_dir)
    templates = pm.list_templates()
    default = next(t for t in templates if t["name"] == "default")
    assert default["description"] == "Default template"


def test_get_template(template_dir):
    pm = PromptManager(template_dir=template_dir)
    t = pm.get_template("medical")
    assert "medical analyst" in t["system_prompt"]


def test_fallback_to_default(template_dir):
    pm = PromptManager(template_dir=template_dir)
    t = pm.get_template("nonexistent")
    assert "default" in t["user_prompt_template"].lower() or "Title=" in t["user_prompt_template"]


def test_render_with_variables(template_dir):
    pm = PromptManager(template_dir=template_dir)
    result = pm.render("default", {"title": "Test Paper", "authors": "Author A", "year": 2024})
    assert "Test Paper" in result
    assert "Author A" in result
    assert "2024" in result


def test_render_medical(template_dir):
    pm = PromptManager(template_dir=template_dir)
    result = pm.render("medical", {"title": "Clinical Trial X", "authors": "Dr. Smith"})
    assert "Clinical Trial X" in result
    assert "Dr. Smith" in result


def test_fallback_hardcoded(tmp_path):
    """When no templates exist, should use hardcoded fallback."""
    empty = tmp_path / "empty"
    empty.mkdir()
    pm = PromptManager(template_dir=empty)
    t = pm.get_template("anything")
    assert len(t["system_prompt"]) > 0
    assert len(t["user_prompt_template"]) > 0


def test_empty_dir(tmp_path):
    """Empty template directory should not crash."""
    empty = tmp_path / "empty"
    empty.mkdir()
    pm = PromptManager(template_dir=empty)
    assert pm.list_templates() == []


def test_render_missing_vars_safe(template_dir):
    """Missing variables should not crash (safe fallback)."""
    pm = PromptManager(template_dir=template_dir)
    result = pm.render("default", {"title": "Only Title"})
    assert "Only Title" in result
