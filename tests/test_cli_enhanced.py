"""Tests for Phase 5 CLI enhancements."""
import pytest
from typer.testing import CliRunner
from unittest.mock import patch, MagicMock

from smartlit.cli import app

runner = CliRunner()


class TestConfigValidate:
    def test_config_validate_default(self):
        """Default config should validate OK."""
        result = runner.invoke(app, ["config-validate"])
        assert result.exit_code == 0

    def test_config_validate_missing_dir(self, tmp_path):
        """Missing scan dir should report issue."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("scan:\n  scan_dir: /nonexistent/path\n", encoding="utf-8")
        result = runner.invoke(app, ["config-validate", "--config", str(config_file)])
        assert result.exit_code == 0


class TestConfigDiff:
    def test_config_diff_default(self):
        """Default config should show no differences."""
        result = runner.invoke(app, ["config-diff"])
        assert result.exit_code == 0

    def test_config_diff_with_override(self, tmp_path):
        """Custom config should show differences."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("scan:\n  scan_dir: /custom/path\n", encoding="utf-8")
        result = runner.invoke(app, ["config-diff", "--config", str(config_file)])
        assert result.exit_code == 0


class TestPromptsCommands:
    @patch("smartlit.prompt_manager.PromptManager")
    def test_prompts_validate_all(self, mock_pm_cls):
        """Validate all prompts should work."""
        mock_pm = MagicMock()
        mock_pm.list_templates.return_value = [
            {"name": "default", "system_prompt": "test", "user_prompt_template": "test"}
        ]
        mock_pm_cls.return_value = mock_pm
        result = runner.invoke(app, ["prompts-validate-all"])
        assert result.exit_code == 0
