"""Tests for PromptOptimizer (Phase 5 T5.3)."""
import pytest

from smartlit.prompt_optimizer import (
    PromptOptimizer,
    OptimizationResult,
    _estimate_tokens,
    _is_protected,
)


# ---------------------------------------------------------------------------
# Helper fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def opt():
    """Return an enabled PromptOptimizer with default settings."""
    return PromptOptimizer(enabled=True)


@pytest.fixture
def opt_factory():
    """Factory fixture for custom optimizer instances."""
    def _factory(**kwargs):
        kwargs.setdefault("enabled", True)
        return PromptOptimizer(**kwargs)
    return _factory


# ===========================================================================
# Disabled mode
# ===========================================================================

class TestDisabledMode:
    def test_disabled_returns_original_text(self):
        optimizer = PromptOptimizer(enabled=False)
        text = "line one\n\n\n\nline two"
        result = optimizer.optimize(text)
        assert result.original is text
        assert result.optimized is text
        assert result.savings_percent == 0.0
        assert result.steps_applied == ["disabled"]

    def test_disabled_does_not_munge_anything(self):
        optimizer = PromptOptimizer(enabled=False)
        text = "重复\n重复\n\n\n\n保持不变"
        result = optimizer.optimize(text)
        assert result.optimized == text


# ===========================================================================
# Remove extra blank lines
# ===========================================================================

class TestRemoveExtraBlankLines:
    def test_three_or_more_blanks_collapsed_to_one(self, opt):
        text = "aaa\n\n\n\nbbb"
        result = opt.optimize(text)
        assert "\n\n\n" not in result.optimized
        assert "aaa\n\nbbb" == result.optimized

    def test_two_blanks_left_untouched(self, opt):
        text = "aaa\n\nbbb"
        result = opt.optimize(text)
        assert "aaa\n\nbbb" == result.optimized

    def test_trailing_whitespace_stripped(self, opt):
        text = "hello   \nworld\t  "
        result = opt.optimize(text)
        for line in result.optimized.split("\n"):
            assert not line.endswith(" ")
            assert not line.endswith("\t")


# ===========================================================================
# Merge duplicate constraints
# ===========================================================================

class TestMergeDuplicateConstraints:
    def test_duplicate_lines_merged(self, opt):
        text = "不要编造\n不要编造\n请诚实回答"
        result = opt.optimize(text)
        assert result.optimized == "不要编造\n请诚实回答"

    def test_first_occurrence_kept(self, opt_factory):
        opt = opt_factory(merge_duplicate_constraints=True)
        text = "第一条: 保持简洁\n第二条: 保持简洁"
        result = opt.optimize(text)
        lines = result.optimized.split("\n")
        assert lines[0] == "第一条: 保持简洁"
        assert len(lines) == 2  # different stripped content, both kept

    def test_protected_lines_never_merged(self, opt):
        text = "必须严格遵守\n必须严格遵守\n普通规则"
        result = opt.optimize(text)
        # Protected lines should both be kept even if identical
        assert result.optimized.count("必须严格遵守") == 2


# ===========================================================================
# Trim verbose examples
# ===========================================================================

class TestTrimVerboseExamples:
    def test_long_example_trimmed(self, opt_factory):
        opt = opt_factory(max_example_length=50)
        long_text = "a" * 100
        text = f"Example: {long_text}"
        result = opt.optimize(text)
        assert result.optimized.endswith("...")
        assert len(result.optimized) <= 50 + len("Example: ") + 3

    def test_short_example_left_unchanged(self, opt):
        text = "Example: short answer"
        result = opt.optimize(text)
        assert "Example: short answer" in result.optimized
        assert "..." not in result.optimized

    def test_protected_example_not_trimmed(self, opt):
        long_text = "a" * 300
        text = f"Example: 必须{long_text}"
        result = opt.optimize(text)
        # Protected line should be fully preserved
        assert f"必须{long_text}" in result.optimized


# ===========================================================================
# Custom preserve_whitelist
# ===========================================================================

class TestCustomWhitelist:
    def test_custom_keyword_preserves_line(self, opt_factory):
        opt = opt_factory(preserve_whitelist=["重要提示"])
        text = "重要提示: 这行很长" + "x" * 200 + "\n普通行"
        result = opt.optimize(text)
        assert "重要提示" in result.optimized
        assert "..." not in result.optimized.split("\n")[0]

    def test_custom_keywords_merged_with_defaults(self, opt_factory):
        opt = opt_factory(preserve_whitelist=["关键"])
        line = "这是关键内容，绝对不能删"
        result = opt.optimize(line)
        assert "绝对不能删" in result.optimized


# ===========================================================================
# OptimizationResult fields
# ===========================================================================

class TestOptimizationResult:
    def test_result_fields_populated(self, opt):
        text = "aaa\n\n\nbbb"
        result = opt.optimize(text)
        assert isinstance(result, OptimizationResult)
        assert result.original == text
        assert result.optimized == "aaa\n\nbbb"
        assert result.original_tokens > 0
        assert result.optimized_tokens > 0
        assert isinstance(result.savings_percent, float)
        assert isinstance(result.steps_applied, list)

    def test_savings_percent_calculated_correctly(self, opt):
        text = "a" * 100 + "\n\n\n\n" + "a" * 100
        result = opt.optimize(text)
        expected_orig = _estimate_tokens(text)
        expected_opt = _estimate_tokens(result.optimized)
        if expected_orig > 0:
            expected_savings = round(
                (expected_orig - expected_opt) / expected_orig * 100, 2
            )
            assert result.savings_percent == expected_savings

    def test_steps_applied_tracks_optimizations(self, opt_factory):
        opt = opt_factory(
            remove_extra_blank_lines=True,
            merge_duplicate_constraints=False,
            trim_verbose_examples=False,
        )
        text = "line\n\n\n\nline"
        result = opt.optimize(text)
        assert "remove_extra_blank_lines" in result.steps_applied
        assert "merge_duplicate_constraints" not in result.steps_applied


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_empty_string(self, opt):
        result = opt.optimize("")
        assert result.optimized == ""
        assert result.savings_percent == 0.0

    def test_all_protected_content_unchanged(self, opt):
        text = "必须遵守规则\n绝对不能违反\n禁止修改此行"
        result = opt.optimize(text)
        assert result.optimized == text

    def test_whitespace_only_string(self, opt):
        text = "   \n\n\n   "
        result = opt.optimize(text)
        # Trailing whitespace stripped, blanks collapsed
        for line in result.optimized.split("\n"):
            assert line == line.strip()


# ===========================================================================
# Standalone helpers
# ===========================================================================

class TestHelpers:
    def test_estimate_tokens_minimum_one(self):
        assert _estimate_tokens("") == 1
        assert _estimate_tokens("ab") == 1

    def test_estimate_tokens_reasonable_range(self):
        text = "这是一段中文混合English的文本" * 10
        tokens = _estimate_tokens(text)
        assert tokens > 1
        assert tokens < len(text)

    def test_is_protected_cjk_keywords(self):
        assert _is_protected("你必须完成这个任务") is True
        assert _is_protected("绝对不可以") is True
        assert _is_protected("禁止烟火") is True
        assert _is_protected("普通文本") is False

    def test_is_protected_english_keywords(self):
        assert _is_protected("you must comply") is True
        assert _is_protected("absolutely no changes") is True
        assert _is_protected("normal text") is False

    def test_is_protected_case_insensitive(self):
        assert _is_protected("MUST be done") is True
        assert _is_protected("Never do this") is True