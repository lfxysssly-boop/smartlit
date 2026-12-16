"""Smoke tests for CLI and prompt data from outside the repository."""
from pathlib import Path

from typer.testing import CliRunner

from smartlit.cli import app
from smartlit.config import load_config
from smartlit.prompt_manager import PromptManager


def test_init_copies_the_bundled_template(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["init", "--output", "settings.yaml"])
    assert result.exit_code == 0, result.output
    output = Path("settings.yaml")
    assert output.is_file()
    assert output.read_bytes() == (Path(__file__).resolve().parents[1] / "config.default.yaml").read_bytes()
    assert load_config(output).mineru.allow_cloud_upload is False


def test_default_templates_work_outside_checkout(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for folder in ("prompts", "prompts/templates"):
        manager = PromptManager(template_dir=folder)
        names = {item["name"] for item in manager.list_templates()}
        assert {"default", "medical", "law"} <= names
        assert manager.get_template("default")["system_prompt"]


def test_workspace_templates_still_take_precedence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("prompts").mkdir()
    Path("prompts/default.yaml").write_text("system_prompt: custom", encoding="utf-8")
    assert PromptManager().get_template("default")["system_prompt"] == "custom"
