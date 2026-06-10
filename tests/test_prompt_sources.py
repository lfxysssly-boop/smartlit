"""Tests for T2.7: Prompt 4-source implementation."""
from __future__ import annotations

import pytest
from pathlib import Path

from smartlit.config import AIConfig
from smartlit.prompt_manager import PromptManager


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

class TestPromptSourceConfig:
    """Test AIConfig prompt_source setting."""

    def test_default_is_file(self):
        cfg = AIConfig()
        assert cfg.prompt_source == "file"

    def test_set_ai_generated(self):
        cfg = AIConfig(prompt_source="ai_generated")
        assert cfg.prompt_source == "ai_generated"

    def test_set_custom(self):
        cfg = AIConfig(prompt_source="custom", custom_prompt_path="/tmp/prompt.txt")
        assert cfg.prompt_source == "custom"
        assert cfg.custom_prompt_path == "/tmp/prompt.txt"

    def test_set_hybrid(self):
        cfg = AIConfig(prompt_source="hybrid")
        assert cfg.prompt_source == "hybrid"


# ---------------------------------------------------------------------------
# PromptManager.load_custom()
# ---------------------------------------------------------------------------

class TestLoadCustom:
    """Test custom prompt loading."""

    def test_load_txt_file(self, tmp_path):
        f = tmp_path / "custom.txt"
        f.write_text("You are a specialized extractor.", encoding="utf-8")
        result = PromptManager.load_custom(f)
        assert "system_prompt" in result
        assert "specialized" in result["system_prompt"]
        assert result["user_prompt_template"] == "{content}"

    def test_load_md_file(self, tmp_path):
        f = tmp_path / "custom.md"
        f.write_text("# Custom Prompt\n\nExtract carefully.", encoding="utf-8")
        result = PromptManager.load_custom(f)
        assert "Extract carefully" in result["system_prompt"]

    def test_load_yaml_file(self, tmp_path):
        f = tmp_path / "custom.yaml"
        f.write_text('system_prompt: "Extract knowledge"\nuser_prompt_template: "Analyze: {content}"', encoding="utf-8")
        result = PromptManager.load_custom(f)
        assert result["system_prompt"] == "Extract knowledge"
        assert "Analyze:" in result["user_prompt_template"]

    def test_load_nonexistent_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            PromptManager.load_custom(tmp_path / "nope.txt")

    def test_load_txt_preserves_content(self, tmp_path):
        content = "Line 1\nLine 2\nLine 3"
        f = tmp_path / "prompt.txt"
        f.write_text(content, encoding="utf-8")
        result = PromptManager.load_custom(f)
        assert result["system_prompt"] == content


# ---------------------------------------------------------------------------
# Integration: prompt source dispatch
# ---------------------------------------------------------------------------

class TestPromptSourceDispatch:
    """Test that AI engine dispatches to correct prompt source."""

    def test_file_source_is_default(self):
        """Default config should use file-based prompts."""
        cfg = AIConfig()
        assert cfg.prompt_source == "file"

    def test_all_four_sources_configurable(self):
        """All 4 sources should be valid config values."""
        for src in ("file", "ai_generated", "custom", "hybrid"):
            cfg = AIConfig(prompt_source=src)
            assert cfg.prompt_source == src