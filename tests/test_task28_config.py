"""Tests for Task 28: Configuration system enhancement."""
import os
import pytest
from pathlib import Path

from smartlit.config import (
    SmartLitConfig,
    load_config,
    validate_config,
    _deep_merge,
    _ENV_MAP,
)


# --- Environment variable override tests ---

class TestEnvOverrides:
    """Test that SMARTLIT_* env vars override config fields."""

    def test_ai_model_override(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_AI_MODEL", "gpt-4o")
        cfg = SmartLitConfig()
        assert cfg.ai.model == "gpt-4o"

    def test_db_path_override(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_DB_PATH", "/tmp/custom.db")
        cfg = SmartLitConfig()
        assert cfg.database.path == "/tmp/custom.db"

    def test_scan_dir_override(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_SCAN_DIR", "/custom/scan")
        cfg = SmartLitConfig()
        assert cfg.scan.scan_dir == "/custom/scan"

    def test_api_port_override(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_API_PORT", "9090")
        cfg = SmartLitConfig()
        assert cfg.api.port == 9090

    def test_log_level_override(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_LOG_LEVEL", "DEBUG")
        cfg = SmartLitConfig()
        assert cfg.logging.level == "DEBUG"

    def test_template_override(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_AI_TEMPLATE", "medical")
        cfg = SmartLitConfig()
        assert cfg.ai.default_template == "medical"

    def test_no_env_uses_defaults(self, monkeypatch):
        """Without env vars, defaults should be used."""
        for key in _ENV_MAP:
            monkeypatch.delenv(key, raising=False)
        cfg = SmartLitConfig()
        assert cfg.ai.model == "gpt-4o-mini"
        assert cfg.database.path == "smartlit.db"

    def test_temperature_override(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_AI_TEMPERATURE", "0.5")
        cfg = SmartLitConfig()
        assert cfg.ai.temperature == 0.5

    def test_concurrent_override(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_AI_CONCURRENT", "10")
        cfg = SmartLitConfig()
        assert cfg.ai.max_concurrent == 10


# --- Multi-environment profile tests ---

class TestProfiles:
    """Test multi-environment config profiles."""

    def test_load_with_profile(self, tmp_path):
        """Profile overlay should merge with base config."""
        base = tmp_path / "config.yaml"
        base.write_text("ai:\n  model: gpt-4o-mini\ndatabase:\n  path: base.db\n", encoding="utf-8")
        overlay = tmp_path / "config.dev.yaml"
        overlay.write_text("ai:\n  model: gpt-4o\ndatabase:\n  path: dev.db\n", encoding="utf-8")

        cfg = load_config(base, profile="dev")
        assert cfg.ai.model == "gpt-4o"
        assert cfg.database.path == "dev.db"

    def test_load_without_profile(self, tmp_path):
        """Without profile, base config is used."""
        base = tmp_path / "config.yaml"
        base.write_text("ai:\n  model: gpt-4o-mini\n", encoding="utf-8")

        cfg = load_config(base)
        assert cfg.ai.model == "gpt-4o-mini"

    def test_missing_profile_uses_base(self, tmp_path):
        """Missing profile file should not crash; uses base."""
        base = tmp_path / "config.yaml"
        base.write_text("ai:\n  model: gpt-4o-mini\n", encoding="utf-8")

        cfg = load_config(base, profile="staging")
        assert cfg.ai.model == "gpt-4o-mini"

    def test_deep_merge(self):
        """_deep_merge should merge nested dicts recursively."""
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        overlay = {"a": {"y": 99, "z": 100}, "c": 4}
        result = _deep_merge(base, overlay)
        assert result["a"]["x"] == 1
        assert result["a"]["y"] == 99
        assert result["a"]["z"] == 100
        assert result["b"] == 3
        assert result["c"] == 4


# --- Validation tests ---

class TestConfigValidation:
    """Test config validation rules."""

    def test_valid_config(self):
        cfg = SmartLitConfig()
        result = validate_config(cfg)
        assert result.valid is True
        assert len(result.errors) == 0

    def test_invalid_port(self):
        cfg = SmartLitConfig()
        cfg.api.port = 99999
        result = validate_config(cfg)
        assert result.valid is False
        assert any("port" in e.lower() for e in result.errors)

    def test_invalid_temperature(self):
        cfg = SmartLitConfig()
        cfg.ai.temperature = 5.0
        result = validate_config(cfg)
        assert result.valid is False
        assert any("temperature" in e.lower() for e in result.errors)

    def test_invalid_concurrent(self):
        cfg = SmartLitConfig()
        cfg.ai.max_concurrent = 0
        result = validate_config(cfg)
        assert result.valid is False
        assert any("max_concurrent" in e.lower() for e in result.errors)

    def test_invalid_retries(self):
        cfg = SmartLitConfig()
        cfg.ai.max_retries = -1
        result = validate_config(cfg)
        assert result.valid is False
        assert any("max_retries" in e.lower() for e in result.errors)

    def test_nonexistent_scan_dir_warning(self):
        cfg = SmartLitConfig()
        cfg.scan.scan_dir = "/nonexistent/path/that/does/not/exist"
        result = validate_config(cfg)
        assert any("scan" in w.lower() for w in result.warnings)

    def test_boundary_port_values(self):
        """Ports 1 and 65535 should be valid."""
        cfg = SmartLitConfig()
        cfg.api.port = 1
        assert validate_config(cfg).valid
        cfg.api.port = 65535
        assert validate_config(cfg).valid

    def test_boundary_temperature(self):
        cfg = SmartLitConfig()
        cfg.ai.temperature = 0.0
        assert validate_config(cfg).valid
        cfg.ai.temperature = 2.0
        assert validate_config(cfg).valid
