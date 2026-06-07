"""Tests for smartlit.prompt_generator (Phase 4 T4.3)."""
from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from smartlit.prompt_generator import PromptGenerator
from smartlit.prompt_manager import PromptManager


class TestPromptGenerator:

    def _make_generator(self, tmp_path):
        tmpl_dir = Path(tmp_path) / "templates"
        tmpl_dir.mkdir(parents=True, exist_ok=True)
        pm = PromptManager(template_dir=str(tmpl_dir))
        return PromptGenerator(prompt_manager=pm, template_dir=str(tmpl_dir))

    def test_validate_template_valid(self):
        gen = self._make_generator(tempfile.mkdtemp())
        tmpl = {
            "system_prompt": "You are an expert.",
            "user_prompt_template": "Extract from: {title} {content}",
        }
        assert gen.validate_template(tmpl) is True

    def test_validate_template_missing_system(self):
        gen = self._make_generator(tempfile.mkdtemp())
        tmpl = {"user_prompt_template": "Extract: {content}"}
        assert gen.validate_template(tmpl) is False

    def test_validate_template_missing_content_placeholder(self):
        gen = self._make_generator(tempfile.mkdtemp())
        tmpl = {"system_prompt": "Expert", "user_prompt_template": "No placeholder here"}
        assert gen.validate_template(tmpl) is False

    def test_generate_fallback(self):
        gen = self._make_generator(tempfile.mkdtemp())
        result = gen._generate_fallback("psychology")
        assert "psychology" in result["system_prompt"]
        assert "{content}" in result["user_prompt_template"]
        assert result["description"] is not None

    def test_generate_for_existing_discipline(self):
        tmp = tempfile.mkdtemp()
        tmpl_dir = Path(tmp) / "templates"
        tmpl_dir.mkdir()
        # Create a template file
        import yaml
        tmpl_file = tmpl_dir / "medicine.yaml"
        with open(tmpl_file, "w") as f:
            yaml.dump({"name": "medicine", "system_prompt": "test", "user_prompt_template": "test {content}"}, f)
        pm = PromptManager(template_dir=str(tmpl_dir))
        gen = PromptGenerator(prompt_manager=pm, template_dir=str(tmpl_dir))
        result = gen.generate_for_discipline("medicine")
        assert result is not None
        assert result.get("system_prompt") == "test"

    def test_save_and_reload_template(self):
        tmp = tempfile.mkdtemp()
        tmpl_dir = Path(tmp) / "templates"
        tmpl_dir.mkdir()
        pm = PromptManager(template_dir=str(tmpl_dir))
        gen = PromptGenerator(prompt_manager=pm, template_dir=str(tmpl_dir))
        tmpl = gen._generate_fallback("sociology")
        gen._save_template("sociology", tmpl)
        # Verify saved file exists
        assert (tmpl_dir / "sociology.yaml").exists()
        # Verify it can be loaded
        import yaml
        with open(tmpl_dir / "sociology.yaml") as f:
            data = yaml.safe_load(f)
        assert data["name"] == "sociology"
        assert "{content}" in data["user_prompt_template"]

    def test_get_or_generate_existing(self):
        tmp = tempfile.mkdtemp()
        tmpl_dir = Path(tmp) / "templates"
        tmpl_dir.mkdir()
        import yaml
        with open(tmpl_dir / "default.yaml", "w") as f:
            yaml.dump({"name": "default", "system_prompt": "sys", "user_prompt_template": "usr {content}"}, f)
        pm = PromptManager(template_dir=str(tmpl_dir))
        gen = PromptGenerator(prompt_manager=pm, template_dir=str(tmpl_dir))
        result = gen.get_or_generate("default")
        assert result["system_prompt"] == "sys"

    def test_get_or_generate_fallback_to_default(self):
        tmp = tempfile.mkdtemp()
        tmpl_dir = Path(tmp) / "templates"
        tmpl_dir.mkdir()
        import yaml
        with open(tmpl_dir / "default.yaml", "w") as f:
            yaml.dump({"name": "default", "system_prompt": "default sys", "user_prompt_template": "default {content}"}, f)
        pm = PromptManager(template_dir=str(tmpl_dir))
        gen = PromptGenerator(prompt_manager=pm, template_dir=str(tmpl_dir))
        with patch.object(gen, 'generate_for_discipline', return_value=None):
            result = gen.get_or_generate("nonexistent_discipline")
            assert result["system_prompt"] == "default sys"

    def test_improve_template_no_existing(self):
        gen = self._make_generator(tempfile.mkdtemp())
        result = gen.improve_template("nonexistent", "needs improvement")
        assert result is None
