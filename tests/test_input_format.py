"""Tests for T2.5: Input format selection (auto/md/json)."""
from __future__ import annotations

import pytest

from smartlit.config import AIConfig
from smartlit.ai_engine import AIEngine


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

class TestInputFormatConfig:
    """Test AIConfig input_format setting."""

    def test_default_is_auto(self):
        cfg = AIConfig()
        assert cfg.input_format == "auto"

    def test_set_md(self):
        cfg = AIConfig(input_format="md")
        assert cfg.input_format == "md"

    def test_set_json(self):
        cfg = AIConfig(input_format="json")
        assert cfg.input_format == "json"


# ---------------------------------------------------------------------------
# _should_use_json()
# ---------------------------------------------------------------------------

class TestShouldUseJson:
    """Test auto-detection of when JSON format is better."""

    def test_plain_text_returns_false(self):
        engine = AIEngine.__new__(AIEngine)
        engine.config = AIConfig()
        content = "This is a simple paper about machine learning."
        assert engine._should_use_json(content) is False

    def test_many_formulas_returns_true(self):
        engine = AIEngine.__new__(AIEngine)
        engine.config = AIConfig()
        content = "The equation $$\\frac{a}{b}$$ and $$\\sum x$$ and $$\\int y$$ and $$\\begin{matrix}1\\end{matrix}$$ and $$\\frac{c}{d}$$ and $$\\frac{e}{f}$$"
        assert engine._should_use_json(content) is True

    def test_many_tables_returns_true(self):
        engine = AIEngine.__new__(AIEngine)
        engine.config = AIConfig()
        lines = ["|---|---|---|"] * 5
        content = "\n".join(lines)
        assert engine._should_use_json(content) is True

    def test_mixed_content_below_threshold(self):
        engine = AIEngine.__new__(AIEngine)
        engine.config = AIConfig()
        content = "Some text with $$\\frac{a}{b}$$ one formula and |---| one table"
        assert engine._should_use_json(content) is False

    def test_html_tables_detected(self):
        engine = AIEngine.__new__(AIEngine)
        engine.config = AIConfig()
        content = "<table><tr><td>data</td></tr></table>" * 5
        assert engine._should_use_json(content) is True