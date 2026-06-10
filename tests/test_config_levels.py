"""Tests for P1.6: Config level filtering (basic/advanced/expert)."""
from __future__ import annotations

from smartlit.config import SmartLitConfig


class TestConfigLevels:
    """Verify get_config_level returns correct fields per level."""

    def test_basic_has_core_fields(self) -> None:
        config = SmartLitConfig()
        basic = config.get_config_level("basic")
        assert "scan" in basic
        assert "ai" in basic
        assert "obsidian" in basic
        assert basic["ai"]["model"] == "gpt-4o-mini"

    def test_advanced_includes_basic(self) -> None:
        config = SmartLitConfig()
        advanced = config.get_config_level("advanced")
        assert "scan" in advanced
        assert "ai" in advanced
        assert "cleaner" in advanced
        assert "classifier" in advanced

    def test_expert_includes_all(self) -> None:
        config = SmartLitConfig()
        expert = config.get_config_level("expert")
        assert "scan" in expert
        assert "ai" in expert
        assert "cleaner" in expert
        assert "classifier" in expert
        assert "mineru" in expert
        assert "model_fallback" in expert

    def test_expert_has_fuzzy_threshold(self) -> None:
        config = SmartLitConfig()
        expert = config.get_config_level("expert")
        assert "fuzzy_similarity_threshold" in expert.get("classifier", {})

    def test_expert_has_hybrid_mode(self) -> None:
        config = SmartLitConfig()
        expert = config.get_config_level("expert")
        assert "prompt_hybrid_mode" in expert.get("ai", {})

    def test_basic_excludes_advanced_fields(self) -> None:
        config = SmartLitConfig()
        basic = config.get_config_level("basic")
        assert "cleaner" not in basic
        assert "classifier" not in basic

    def test_invalid_level_falls_back_to_basic(self) -> None:
        config = SmartLitConfig()
        result = config.get_config_level("invalid")
        basic = config.get_config_level("basic")
        assert result == basic

    def test_basic_count_limited(self) -> None:
        config = SmartLitConfig()
        basic = config.get_config_level("basic")
        # basic should have few top-level sections
        assert len(basic) <= 4
