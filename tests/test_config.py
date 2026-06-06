from pathlib import Path

from smartlit.config import load_config


CONFIG_DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.default.yaml"


def test_default_config_loads():
    """config.default.yaml loads into SmartLitConfig with non-null scan_dir and ai.model."""
    cfg = load_config(CONFIG_DEFAULT_PATH)
    assert cfg.scan.scan_dir is not None
    assert cfg.ai.model is not None


def test_config_ai_defaults():
    """AI config has correct default granularity, retries, and timeout."""
    cfg = load_config(CONFIG_DEFAULT_PATH)
    assert cfg.ai.default_granularity == "abstract"
    assert cfg.ai.max_retries == 3
    assert cfg.ai.timeout_seconds > 0


def test_config_obsidian_defaults():
    """Obsidian config has non-null vault_path and note_template."""
    cfg = load_config(CONFIG_DEFAULT_PATH)
    assert cfg.obsidian.vault_path is not None
    assert cfg.obsidian.note_template is not None