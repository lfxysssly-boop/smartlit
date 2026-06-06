"""Configuration system for SmartLit."""

from pathlib import Path
from typing import Optional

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
    default_granularity: str = "abstract"
    max_retries: int = 3
    timeout_seconds: int = 120
    max_concurrent: int = 5
    temperature: float = 0.1
    cache_enabled: bool = True


class MinerUConfig(BaseModel):
    """MinerU document parser configuration."""

    enabled: bool = True
    output_format: str = "markdown"
    extract_images: bool = True
    extract_tables: bool = True
    memory_limit_mb: int = 2048


class ObsidianConfig(BaseModel):
    """Obsidian vault integration configuration."""

    vault_path: str = "~/Documents/ObsidianVault"
    output_folder: str = "文献笔记"
    note_template: str = "default"
    link_style: str = "wiki"
    add_frontmatter: bool = True
    add_source_link: bool = True


class DatabaseConfig(BaseModel):
    """Database configuration."""

    path: str = "smartlit.db"


class LoggingConfig(BaseModel):
    """Logging configuration."""

    level: str = "INFO"
    file: Optional[str] = "smartlit.log"
    format: str = "structured"


class SmartLitConfig(BaseModel):
    """Root configuration for SmartLit."""

    scan: ScanConfig = Field(default_factory=ScanConfig)
    ai: AIConfig = Field(default_factory=AIConfig)
    mineru: MinerUConfig = Field(default_factory=MinerUConfig)
    obsidian: ObsidianConfig = Field(default_factory=ObsidianConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)


def load_config(path: Path | str = "config.default.yaml") -> SmartLitConfig:
    """Load configuration from a YAML file, merging with defaults.

    Missing fields in the YAML will use Pydantic defaults.
    """
    path = Path(path)
    if path.exists():
        with open(path, encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
    else:
        raw = {}

    return SmartLitConfig(
        scan=ScanConfig(**raw.get("scan", {})),
        ai=AIConfig(**raw.get("ai", {})),
        mineru=MinerUConfig(**raw.get("mineru", {})),
        obsidian=ObsidianConfig(**raw.get("obsidian", {})),
        database=DatabaseConfig(**raw.get("database", {})),
        logging=LoggingConfig(**raw.get("logging", {})),
    )