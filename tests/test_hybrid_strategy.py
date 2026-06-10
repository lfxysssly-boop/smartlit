"""Tests for P1.9: Prompt hybrid strategy configurable."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smartlit.config import AIConfig
from smartlit.prompt_manager import PromptManager


class TestHybridModeConfig:
    """Verify prompt_hybrid_mode is configurable."""

    def test_default_value(self) -> None:
        """Default hybrid mode should be 'append'."""
        config = AIConfig()
        assert config.prompt_hybrid_mode == "append"

    def test_append_valid(self) -> None:
        config = AIConfig(prompt_hybrid_mode="append")
        assert config.prompt_hybrid_mode == "append"

    def test_replace_empty_valid(self) -> None:
        config = AIConfig(prompt_hybrid_mode="replace_empty")
        assert config.prompt_hybrid_mode == "replace_empty"

    def test_merge_valid(self) -> None:
        config = AIConfig(prompt_hybrid_mode="merge")
        assert config.prompt_hybrid_mode == "merge"

    def test_invalid_mode_rejected(self) -> None:
        with pytest.raises(ValidationError):
            AIConfig(prompt_hybrid_mode="invalid")


class TestMergeTemplates:
    """Verify merge_templates behavior for three strategies."""

    DEFAULT = {
        "system_prompt": "You are an analyst.",
        "user_prompt_template": "Extract from {title}.",
    }
    CUSTOM = {
        "system_prompt": "Custom system prompt.",
        "user_prompt_template": "Custom user template for {title}.",
    }

    def test_append_merges_content(self) -> None:
        """append: custom content appended to default."""
        result = PromptManager.merge_templates(self.DEFAULT, self.CUSTOM, "append")
        assert "You are an analyst." in result["system_prompt"]
        assert "Custom system prompt." in result["system_prompt"]
        assert "Extract from" in result["user_prompt_template"]
        assert "Custom user template" in result["user_prompt_template"]

    def test_append_preserves_default(self) -> None:
        """append: default content is preserved."""
        result = PromptManager.merge_templates(self.DEFAULT, self.CUSTOM, "append")
        assert result["system_prompt"].startswith("You are an analyst.")

    def test_replace_empty_fills_empty_fields(self) -> None:
        """replace_empty: only fills empty fields in default."""
        default_with_empty = {
            "system_prompt": "You are an analyst.",
            "user_prompt_template": "",
        }
        result = PromptManager.merge_templates(default_with_empty, self.CUSTOM, "replace_empty")
        # system_prompt was non-empty, should remain unchanged
        assert result["system_prompt"] == "You are an analyst."
        # user_prompt_template was empty, should be filled
        assert result["user_prompt_template"] == "Custom user template for {title}."

    def test_replace_empty_keeps_nonempty(self) -> None:
        """replace_empty: non-empty default fields are not overwritten."""
        result = PromptManager.merge_templates(self.DEFAULT, self.CUSTOM, "replace_empty")
        assert result["system_prompt"] == "You are an analyst."
        assert result["user_prompt_template"] == "Extract from {title}."

    def test_merge_overrides_all(self) -> None:
        """merge: custom overrides all non-empty fields."""
        result = PromptManager.merge_templates(self.DEFAULT, self.CUSTOM, "merge")
        assert result["system_prompt"] == "Custom system prompt."
        assert result["user_prompt_template"] == "Custom user template for {title}."

    def test_merge_skips_empty_custom(self) -> None:
        """merge: empty custom fields don't override default."""
        custom_partial = {"system_prompt": "Custom only.", "user_prompt_template": ""}
        result = PromptManager.merge_templates(self.DEFAULT, custom_partial, "merge")
        assert result["system_prompt"] == "Custom only."
        assert result["user_prompt_template"] == "Extract from {title}."

    def test_unknown_mode_falls_back_to_append(self) -> None:
        """Unknown mode should fall back to append behavior."""
        result = PromptManager.merge_templates(self.DEFAULT, self.CUSTOM, "unknown")
        append_result = PromptManager.merge_templates(self.DEFAULT, self.CUSTOM, "append")
        assert result == append_result

    def test_custom_has_extra_fields(self) -> None:
        """Custom template with extra fields should add them."""
        custom_extra = {**self.CUSTOM, "extra_field": "extra value"}
        result = PromptManager.merge_templates(self.DEFAULT, custom_extra, "merge")
        assert result["extra_field"] == "extra value"