"""Tests for T2.4: Watermark 3-level strategy."""
from __future__ import annotations

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from smartlit.config import CleanerConfig
from smartlit.pdf_cleaner import PDFCleaner


# ---------------------------------------------------------------------------
# CleanerConfig: watermark levels
# ---------------------------------------------------------------------------

class TestWatermarkConfig:
    """Test watermark configuration."""

    def test_default_watermark_level_is_zero(self):
        cfg = CleanerConfig()
        assert cfg.watermark_level == 0

    def test_watermark_auto_ai_supplement_default(self):
        cfg = CleanerConfig()
        assert cfg.watermark_auto_ai_supplement is True

    def test_watermark_level_1_balanced(self):
        cfg = CleanerConfig(watermark_level=1)
        assert cfg.watermark_level == 1

    def test_watermark_level_2_aggressive(self):
        cfg = CleanerConfig(watermark_level=2)
        assert cfg.watermark_level == 2


# ---------------------------------------------------------------------------
# PDFCleaner: watermark dispatch
# ---------------------------------------------------------------------------

class TestWatermarkDispatch:
    """Test that clean() dispatches to correct watermark handler."""

    def test_safe_mode_does_nothing(self):
        """Level 0 should not call any watermark methods."""
        cfg = CleanerConfig(watermark_level=0)
        cleaner = PDFCleaner(config=cfg)
        page = MagicMock()
        cleaner._handle_watermark(page, 0)
        # Should return without modifying page
        page.assert_not_called()

    def test_balanced_mode_calls_known_and_fade(self, caplog):
        """Level 1 should call _remove_known_watermarks and _fade_gray_watermarks."""
        cfg = CleanerConfig(watermark_level=1)
        cleaner = PDFCleaner(config=cfg)
        page = MagicMock()
        page.get.return_value = None
        with patch.object(cleaner, '_remove_known_watermarks') as mock_known, \
             patch.object(cleaner, '_fade_gray_watermarks') as mock_fade:
            cleaner._handle_watermark(page, 0)
            mock_known.assert_called_once()
            mock_fade.assert_called_once()

    def test_aggressive_mode_warns_l3_experimental(self, caplog):
        """Level 2 should log L3 experimental warning."""
        cfg = CleanerConfig(watermark_level=2)
        cleaner = PDFCleaner(config=cfg)
        page = MagicMock()
        page.get.return_value = None
        with patch.object(cleaner, '_remove_known_watermarks'), \
             patch.object(cleaner, '_remove_watermark_annotations'), \
             patch.object(cleaner, '_fade_gray_watermarks'), \
             caplog.at_level(logging.WARNING):
            cleaner._handle_watermark(page, 0)
        assert any("L3" in r.message or "EXPERIMENTAL" in r.message for r in caplog.records)

    def test_unknown_level_warns(self, caplog):
        """Unknown level should log warning."""
        cfg = CleanerConfig(watermark_level=99)
        cleaner = PDFCleaner(config=cfg)
        page = MagicMock()
        with caplog.at_level(logging.WARNING):
            cleaner._handle_watermark(page, 0)
        assert any("Unknown" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Watermark fade method
# ---------------------------------------------------------------------------

class TestFadeGrayWatermarks:
    """Test _fade_gray_watermarks method."""

    def test_balanced_calls_with_margins_only(self, caplog):
        cfg = CleanerConfig(watermark_level=1)
        cleaner = PDFCleaner(config=cfg)
        page = MagicMock()
        with caplog.at_level(logging.INFO), \
             patch("smartlit.pdf_cleaner.HAS_FITZ", True):
            cleaner._fade_gray_watermarks(page, 0, full_page=False)
        assert any("margins only" in r.message for r in caplog.records)

    def test_aggressive_calls_with_full_page(self, caplog):
        cfg = CleanerConfig(watermark_level=2)
        cleaner = PDFCleaner(config=cfg)
        page = MagicMock()
        with caplog.at_level(logging.INFO), \
             patch("smartlit.pdf_cleaner.HAS_FITZ", True):
            cleaner._fade_gray_watermarks(page, 0, full_page=True)
        assert any("full page" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# System prompt: watermark ignore instruction
# ---------------------------------------------------------------------------

class TestWatermarkPrompt:
    """Test that system prompt contains watermark ignore instruction."""

    def test_system_default_has_watermark_section(self):
        content = Path("prompts/system_default.txt").read_text(encoding="utf-8")
        assert "水印" in content
        assert "忽略" in content or "ignore" in content.lower()

    def test_system_default_mentions_common_watermarks(self):
        content = Path("prompts/system_default.txt").read_text(encoding="utf-8")
        assert "仅供学习" in content or "试用版" in content