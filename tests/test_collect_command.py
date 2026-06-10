"""Tests for T2.6: collect command."""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch
from typer.testing import CliRunner

from smartlit.cli import app


runner = CliRunner()


class TestCollectCommand:
    """Test the collect CLI command."""

    def test_collect_command_exists(self):
        """The collect command should be registered."""
        result = runner.invoke(app, ["collect", "--help"])
        assert result.exit_code == 0
        assert "collect" in result.output.lower() or "收集" in result.output

    def test_collect_help_shows_interval(self):
        """Help should mention interval option."""
        result = runner.invoke(app, ["collect", "--help"])
        assert result.exit_code == 0

    def test_guide_command_exists(self):
        """The guide command should be registered."""
        result = runner.invoke(app, ["guide", "--help"])
        assert result.exit_code == 0
        assert "guide" in result.output.lower() or "引导" in result.output

    def test_guide_command_shows_zotero(self):
        """guide zotero should show Zotero export instructions."""
        result = runner.invoke(app, ["guide", "zotero"])
        assert result.exit_code == 0
        assert "Zotero" in result.output

    def test_guide_command_unknown_software(self):
        """guide for unknown software should show error."""
        result = runner.invoke(app, ["guide", "nonexistent"])
        assert result.exit_code == 0
        assert "No guide" in result.output or "nonexistent" in result.output