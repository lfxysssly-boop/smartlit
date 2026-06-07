"""Configuration system for SmartLit."""

from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field


class ScanConfig(BaseModel):
    """Scanner configuration."""

    scan_dir: str = "~/Documents/文献库"
    file_extensions: list[str] = Field(
        default_factory=lambda: [".pdf", ".caj", ".nh", ".kdh", ".docx"]
    )
    ignore_patterns: list[str] = Field(
        default_factory=lambda: ["*.tmp", ".*", "~*"]
    )
    watch_mode: bool = False


class AIConfig(BaseModel):
    """AI extraction configuration."""

    model: str = "gpt-4o-mini"
    api_base: Optional[str] = None
    api_key_env: str = "OPENAI_API_KEY"
    default_granularity: Literal["abstract", "full_text", "custom"] = "abstract"
    max_retries: int = 3
    timeout_seconds: int = 120
    max_concurrent: int = 5
    temperature: float = 0.1
    cache_enabled: bool = True


class MinerUConfig(BaseModel):
    """MinerU document parser configuration.

    Backend modes:
      - "cloud_agent": MinerU Agent API (no token, 10MB/20 pages)
      - "cloud_v4":    MinerU v4 API (token required, 200MB/200 pages)
      - "local_cli":   Local MinerU CLI via subprocess (requires `magic-pdf` in PATH)
      - "local_python": Local MinerU Python API (requires `magic-pdf` package)
      - "markitdown":   Microsoft markitdown library (requires `markitdown` package)
    """

    enabled: bool = True
    backend: Literal["cloud_agent", "cloud_v4", "local_cli", "local_python", "markitdown"] = "cloud_agent"
    output_format: Literal["markdown", "json", "text"] = "markdown"
    extract_images: bool = True
    extract_tables: bool = True
    memory_limit_mb: int = 2048

    # Cloud API settings
    api_token: Optional[str] = None
    api_token_env: str = "MINERU_API_TOKEN"  # env var name for token
    api_base_url: str = "https://mineru.net/api"
    model_version: Literal["pipeline", "vlm", "MinerU-HTML"] = "vlm"
    language: str = "ch"
    poll_timeout: int = 300
    poll_interval: int = 5
    enable_ocr: bool = False
    enable_formula: bool = True

    # Local settings
    local_cli_path: str = "magic-pdf"
    local_backend: Literal["pipeline", "vlm"] = "pipeline"


class ObsidianConfig(BaseModel):
    """Obsidian vault integration configuration."""

    vault_path: str = "~/Documents/ObsidianVault"
    output_folder: str = "文献笔记"
    note_template: str = "default"
    link_style: Literal["wiki", "markdown"] = "wiki"
    add_frontmatter: bool = True
    add_source_link: bool = True


class DatabaseConfig(BaseModel):
    """Database configuration."""

    path: str = "smartlit.db"


class LoggingConfig(BaseModel):
    """Logging configuration."""

    level: str = "INFO"
    file: Optional[str] = "smartlit.log"
    format: Literal["structured", "plain"] = "structured"


class CleanerConfig(BaseModel):
    """PDF cleaner configuration."""

    enabled: bool = True
    watermark_level: int = 0  # 0=safest, 1=selective, 2=aggressive
    remove_metadata: bool = True
    output_dir: str = "cleaned_output"


class ConverterConfig(BaseModel):
    """Format converter configuration."""

    enabled: bool = True
    libreoffice_path: Optional[str] = None  # optional explicit path
    output_dir: str = "converted_output"
    fallback_to_stub: bool = True  # Tier 3: create stub PDF


class ZoteroConfig(BaseModel):
    """Zotero connector configuration."""

    enabled: bool = False  # opt-in, since Zotero may not be installed
    db_path: Optional[str] = None  # explicit path override
    storage_path: Optional[str] = None  # Zotero storage directory override
    auto_discover: bool = True


class SmartLitConfig(BaseModel):
    """Root configuration for SmartLit."""

    scan: ScanConfig = Field(default_factory=ScanConfig)
    ai: AIConfig = Field(default_factory=AIConfig)
    mineru: MinerUConfig = Field(default_factory=MinerUConfig)
    obsidian: ObsidianConfig = Field(default_factory=ObsidianConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    cleaner: CleanerConfig = Field(default_factory=CleanerConfig)
    converter: ConverterConfig = Field(default_factory=ConverterConfig)
    zotero: ZoteroConfig = Field(default_factory=ZoteroConfig)


def load_config(path: Path | str = "config.default.yaml") -> SmartLitConfig:
    """Load configuration from a YAML file, merging with defaults."""
    path = Path(path)
    if path.exists():
        with open(path, encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
    else:
        raw = {}
    return SmartLitConfig.model_validate(raw)
