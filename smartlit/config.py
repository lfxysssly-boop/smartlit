"""Configuration system for SmartLit (Task 28 + Phase 2.1 enhanced + Phase 4).

Supports environment variable overrides, multi-environment profiles,
and validation rules.
"""
from __future__ import annotations

from dataclasses import dataclass, field as datafield

import os
from pathlib import Path
from typing import Any, Literal, Optional

import yaml
from pydantic import BaseModel, Field, StrictBool, model_validator


class ScanConfig(BaseModel):
    """Scanner configuration."""

    scan_dir: str = "~/Documents/文献库"
    file_extensions: list[str] = Field(
        default_factory=lambda: [".pdf", ".caj", ".nh", ".kdh", ".docx", ".wd", ".vip"]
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
    default_granularity: Literal["minimal", "standard", "full_text"] = "minimal"
    max_retries: int = 3
    timeout_seconds: int = 120
    max_concurrent: int = 5
    temperature: float = 0.1
    cache_enabled: bool = True
    default_template: str = "default"
    input_format: str = "auto"
    prompt_source: str = "file"
    custom_prompt_path: str | None = None
    prompt_hybrid_mode: Literal["append", "replace_empty", "merge"] = "append"


class MinerUConfig(BaseModel):
    """MinerU document parser configuration."""

    enabled: bool = True
    backend: Literal["cloud_agent", "cloud_v4", "local_cli", "local_python", "markitdown"] = "markitdown"
    allow_cloud_upload: StrictBool = False
    output_format: Literal["markdown", "json", "text"] = "markdown"
    extract_images: bool = True
    extract_tables: bool = True
    memory_limit_mb: int = 2048

    api_token: Optional[str] = None
    api_token_env: str = "MINERU_API_TOKEN"
    api_base_url: str = "https://mineru.net/api"
    model_version: Literal["pipeline", "vlm", "MinerU-HTML"] = "vlm"
    language: str = "ch"
    poll_timeout: int = 300
    poll_interval: int = 5
    enable_ocr: bool = False
    enable_formula: bool = True

    local_cli_path: str = "magic-pdf"
    local_backend: Literal["pipeline", "vlm"] = "pipeline"

    # Phase 3: Enhanced capabilities
    auto_detect_language: bool = True
    auto_detect_ocr: bool = True
    max_pages: int = 200
    max_file_size_mb: int = 200
    auto_fallback: bool = True
    preferred_backend_for_office: str = "markitdown"
    cloud_max_pages: int | None = None
    cloud_max_file_size_mb: int | None = None
    local_max_pages: int | None = None
    local_max_file_size_mb: int | None = None

    def get_effective_limits(self) -> tuple[int, int]:
        is_cloud = self.backend in ("cloud_agent", "cloud_v4")
        if is_cloud:
            pages = self.cloud_max_pages if self.cloud_max_pages is not None else self.max_pages
            size = self.cloud_max_file_size_mb if self.cloud_max_file_size_mb is not None else self.max_file_size_mb
        else:
            pages = self.local_max_pages if self.local_max_pages is not None else self.max_pages
            size = self.local_max_file_size_mb if self.local_max_file_size_mb is not None else self.max_file_size_mb
        return pages, size


class ObsidianConfig(BaseModel):
    """Obsidian vault integration configuration."""

    vault_path: str = "~/Documents/ObsidianVault"
    output_folder: str = "文献笔记"
    note_template: str = "default"
    link_style: Literal["wiki", "markdown"] = "wiki"
    add_frontmatter: bool = True
    add_source_link: bool = True
    template_dir: str | None = None
    update_existing: bool = False
    generate_author_pages: bool = True
    generate_topic_pages: bool = True
    generate_journal_pages: bool = True
    generate_year_pages: bool = True
    generate_moc: bool = True
    author_folder: str = "作者"
    topic_folder: str = "研究方向"
    journal_folder: str = "期刊"
    year_folder: str = "年份"


class DatabaseConfig(BaseModel):
    """Database configuration."""

    path: str = "smartlit.db"


class LoggingConfig(BaseModel):
    """Logging configuration."""

    level: str = "INFO"
    file: Optional[str] = "smartlit.log"
    format: Literal["structured", "plain"] = "structured"


class CleanerConfig(BaseModel):
    """PDF cleaner configuration (Phase 2.1 enhanced)."""

    enabled: bool = True
    watermark_level: int = 0
    remove_metadata: bool = True
    output_dir: str = "cleaned_output"
    # Phase 2.1 T1.2: new cleaning features
    rotation_correction: bool = True
    watermark_auto_ai_supplement: bool = True
    border_cropping: bool = True
    blank_page_removal: bool = True
    blank_page_image_threshold: float = 0.03
    border_crop_margin: float = 0.05
    border_dark_threshold: float = 0.90
    # Phase 2.1 T1.3: password handling
    custom_password_dict: str | None = None


class ConverterConfig(BaseModel):
    """Format converter configuration."""

    enabled: bool = True
    libreoffice_path: Optional[str] = None
    caj2pdf_path: Optional[str] = None
    output_dir: str = "converted_output"
    fallback_to_stub: bool = True


class ValidationConfig(BaseModel):
    """Post-conversion quality validation configuration (Phase 2.1 T1.1)."""

    enabled: bool = True
    min_pages: int = 1
    min_file_size_kb: int = 10
    text_sample_count: int = 3
    min_printable_ratio: float = 0.8


class ReportConfig(BaseModel):
    """Conversion report configuration (Phase 2.1 T1.4)."""

    enabled: bool = True
    output_dir: str = "conversion_reports"
    save_individual: bool = True
    save_summary: bool = True


class ImageConverterConfig(BaseModel):
    """Image-to-PDF converter configuration (Phase 2.2 T2.3)."""

    enabled: bool = True
    ocr_enabled: bool = True
    ocr_language: str = "chi_sim+eng"
    supported_formats: list[str] = Field(
        default_factory=lambda: [".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp"]
    )


class ImportHubConfig(BaseModel):
    """Unified import hub configuration (Phase 2.2 T2.7)."""

    enabled: bool = True
    import_dir: str = "~/Documents/文献导入"
    auto_scan: bool = True
    supported_export_formats: list[str] = Field(
        default_factory=lambda: [".ris", ".bib", ".xml", ".csv", ".enw"]
    )


class LanguageDetectorConfig(BaseModel):
    """Language and OCR detection configuration (Phase 3 T3.1)."""

    enabled: bool = True
    sample_pages: int = Field(default=3, ge=1)
    min_chars_per_page: int = Field(default=50, ge=0)
    min_printable_ratio: float = Field(default=0.3, ge=0.0, le=1.0)
    default_language: str = "ch"


class StructuredOutputConfig(BaseModel):
    """Structured output configuration (Phase 3 T3.4)."""

    enabled: bool = False
    output_format: Literal["markdown", "json", "both"] = "markdown"
    include_layout: bool = False
    auto_enable_backends: list[str] = Field(default_factory=lambda: ["markitdown"])


class ZoteroConfig(BaseModel):
    """Zotero connector configuration."""

    enabled: bool = False
    db_path: Optional[str] = None
    storage_path: Optional[str] = None
    auto_discover: bool = True


class APIConfig(BaseModel):
    """Web API configuration."""

    enabled: bool = True
    host: str = "127.0.0.1"
    port: int = 2659
    allow_origins: list[str] = Field(default_factory=lambda: ["*"])
    auth_token: str | None = None
    token_ttl_minutes: int = 60


# --- Phase 4: New configuration classes ---

class SchedulerConfig(BaseModel):
    """Scheduled scanning configuration (Phase 4 T4.1)."""

    enabled: bool = False
    interval_minutes: int = 60
    scan_on_startup: bool = False
    max_consecutive_errors: int = 5


class ClassifierConfig(BaseModel):
    """AI classification configuration (Phase 4 T4.2)."""

    enabled: bool = True
    use_llm: bool = True
    confidence_threshold: float = 0.7
    fallback_to_rules: bool = True
    categories: list[str] = Field(
        default_factory=lambda: [
            "philosophy", "economics", "law", "education", "literature",
            "history", "science", "engineering", "agriculture", "medical",
            "military", "management", "art", "other",
        ]
    )
    fuzzy_similarity_threshold: float = Field(default=0.3, ge=0.0, le=1.0)
    max_research_tags: int = 5
    archive_rules: list[dict[str, str]] = Field(default_factory=list)
    default_archive_folder: str = "未分类"


class NotionSyncConfig(BaseModel):
    """Notion sync configuration (Phase 4 T4.4)."""

    enabled: bool = False
    api_token: Optional[str] = None
    api_token_env: str = "NOTION_API_TOKEN"
    database_id: Optional[str] = None
    sync_fields: list[str] = Field(
        default_factory=lambda: [
            "title", "authors", "year", "doi", "category", "abstract",
        ]
    )


class WebhookConfig(BaseModel):
    """Webhook notification configuration (Phase 4 T4.4)."""

    enabled: bool = False
    urls: list[str] = Field(default_factory=list)
    events: list[str] = Field(
        default_factory=lambda: ["completed", "failed"]
    )
    secret: Optional[str] = None


class FeishuSyncConfig(BaseModel):
    """Feishu (Lark) sync configuration (Phase 3 T3.4)."""

    enabled: bool = False
    app_id: str = ""
    app_secret: str = ""
    app_id_env: str = "FEISHU_APP_ID"
    app_secret_env: str = "FEISHU_APP_SECRET"
    doc_token: Optional[str] = None
    bitable_app_token: Optional[str] = None
    bitable_table_id: Optional[str] = None
    notify_chat_id: Optional[str] = None
    conflict_resolution: Literal["skip", "overwrite", "create_new"] = "skip"
    bitable_field_map: dict[str, str] = Field(default_factory=lambda: {
        "title": "标题",
        "authors": "作者",
        "year": "年份",
        "doi": "DOI",
        "category": "分类",
        "abstract": "摘要",
        "research_tags": "研究标签",
        "quality_score": "质量评分",
    })


class ModelFallbackConfig(BaseModel):
    """Model automatic fallback configuration (Phase 5 T5.1)."""

    enabled: bool = True
    models: list[str] = Field(
        default_factory=lambda: [
            "gpt-4o-mini",
            "gpt-4o",
            "claude-3-haiku-20240307",
        ]
    )
    retry_per_model: int = 2
    timeout_per_model: int = 60
    local_fallback_model: Optional[str] = None


class PromptOptimizationConfig(BaseModel):
    """Token structural trimming configuration (Phase 5 T5.3)."""

    enabled: bool = True
    mode: Literal["structural_only"] = "structural_only"
    remove_extra_blank_lines: bool = True
    merge_duplicate_constraints: bool = True
    trim_verbose_examples: bool = True
    max_example_length: int = 200
    preserve_whitelist: list[str] = Field(
        default_factory=lambda: [
            "绝对", "必须", "禁止", "不允许",
            "严格", "绝不", "不得",
            "absolutely", "must", "never", "strictly", "forbidden",
        ]
    )



class VectorStoreConfig(BaseModel):
    """Vector store (ChromaDB) configuration."""

    enabled: bool = True
    path: str = "chroma_db"
    collection: str = "smartlit_literature"
    auto_increment: bool = True
    batch_size: int = 100
    max_batch_size: int = 500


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
    validation: ValidationConfig = Field(default_factory=ValidationConfig)
    report: ReportConfig = Field(default_factory=ReportConfig)
    image_converter: ImageConverterConfig = Field(default_factory=ImageConverterConfig)
    import_hub: ImportHubConfig = Field(default_factory=ImportHubConfig)
    language_detector: LanguageDetectorConfig = Field(default_factory=LanguageDetectorConfig)
    structured_output: StructuredOutputConfig = Field(default_factory=StructuredOutputConfig)
    zotero: ZoteroConfig = Field(default_factory=ZoteroConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)
    classifier: ClassifierConfig = Field(default_factory=ClassifierConfig)
    notion_sync: NotionSyncConfig = Field(default_factory=NotionSyncConfig)
    webhook: WebhookConfig = Field(default_factory=WebhookConfig)
    vector_store: VectorStoreConfig = Field(default_factory=VectorStoreConfig)
    feishu_sync: FeishuSyncConfig = Field(default_factory=FeishuSyncConfig)
    model_fallback: ModelFallbackConfig = Field(default_factory=ModelFallbackConfig)
    prompt_optimization: PromptOptimizationConfig = Field(default_factory=PromptOptimizationConfig)

    def get_config_level(self, level: str = "basic") -> dict:
        """Return config subset for given level."""
        basic = {
            "scan": self.scan.model_dump(),
            "ai": self.ai.model_dump(),
            "obsidian": self.obsidian.model_dump(),
        }
        if level == "basic":
            return basic
        advanced = {**basic, "cleaner": self.cleaner.model_dump(), "classifier": self.classifier.model_dump()}
        if level == "advanced":
            return advanced
        if level == "expert":
            return {
                **advanced,
                "mineru": self.mineru.model_dump(),
                "model_fallback": self.model_fallback.model_dump(),
            }
        # Unknown level falls back to basic
        return basic

    @model_validator(mode="after")
    def _apply_env_overrides(self) -> "SmartLitConfig":
        """Apply environment variable overrides after loading."""
        _apply_env(self)
        return self


# --- Environment variable mapping ---
_ENV_MAP: dict[str, tuple[str, str]] = {
    "SMARTLIT_AI_MODEL":           ("ai", "model"),
    "SMARTLIT_AI_API_BASE":        ("ai", "api_base"),
    "SMARTLIT_AI_API_KEY_ENV":     ("ai", "api_key_env"),
    "SMARTLIT_AI_GRANULARITY":     ("ai", "default_granularity"),
    "SMARTLIT_AI_MAX_RETRIES":     ("ai", "max_retries"),
    "SMARTLIT_AI_TIMEOUT":         ("ai", "timeout_seconds"),
    "SMARTLIT_AI_CONCURRENT":      ("ai", "max_concurrent"),
    "SMARTLIT_AI_TEMPERATURE":     ("ai", "temperature"),
    "SMARTLIT_SCAN_DIR":           ("scan", "scan_dir"),
    "SMARTLIT_DB_PATH":            ("database", "path"),
    "SMARTLIT_LOG_LEVEL":          ("logging", "level"),
    "SMARTLIT_VAULT_PATH":         ("obsidian", "vault_path"),
    "SMARTLIT_API_HOST":           ("api", "host"),
    "SMARTLIT_API_PORT":           ("api", "port"),
    "SMARTLIT_API_TOKEN":          ("api", "auth_token"),
    "SMARTLIT_MINERU_BACKEND":     ("mineru", "backend"),
    "SMARTLIT_AI_TEMPLATE":        ("ai", "default_template"),
    "SMARTLIT_MINERU_OCR":         ("mineru", "enable_ocr"),
    "SMARTLIT_MINERU_FORMULA":     ("mineru", "enable_formula"),
    "SMARTLIT_LANGUAGE_DETECTOR":  ("language_detector", "enabled"),
    "SMARTLIT_NOTION_TOKEN":       ("notion_sync", "api_token"),
    "SMARTLIT_WEBHOOK_URLS":       ("webhook", "urls"),
    "SMARTLIT_SCHEDULER_ENABLED":  ("scheduler", "enabled"),
    "SMARTLIT_SCHEDULER_INTERVAL": ("scheduler", "interval_minutes"),
    "SMARTLIT_CLASSIFIER_ENABLED": ("classifier", "enabled"),
    "SMARTLIT_CLASSIFIER_USE_LLM": ("classifier", "use_llm"),
}


def _cast_value(field_type: type, raw: str) -> Any:
    """Cast a string env var value to the expected field type."""
    if field_type is bool:
        return raw.lower() in ("true", "1", "yes")
    if field_type is int:
        return int(raw)
    if field_type is float:
        return float(raw)
    return raw


def _apply_env(config: SmartLitConfig) -> None:
    """Override config fields from environment variables."""
    for env_var, (section, field_name) in _ENV_MAP.items():
        raw = os.environ.get(env_var)
        if raw is None:
            continue
        section_obj = getattr(config, section, None)
        if section_obj is None:
            continue
        if not hasattr(section_obj, field_name):
            continue
        field_info = type(section_obj).model_fields.get(field_name)
        if field_info is not None:
            annotation = field_info.annotation
            if hasattr(annotation, "__args__"):
                args = [a for a in annotation.__args__ if a is not type(None)]
                cast_type = args[0] if args else str
            else:
                cast_type = annotation or str
            try:
                value = _cast_value(cast_type, raw)
            except (ValueError, TypeError):
                value = raw
        else:
            value = raw
        setattr(section_obj, field_name, value)


# --- Validation ---

@dataclass
class ConfigValidationResult:
    """Result of config validation."""
    valid: bool = True
    warnings: list[str] = datafield(default_factory=list)
    errors: list[str] = datafield(default_factory=list)


def validate_config(config: SmartLitConfig) -> ConfigValidationResult:
    """Validate a SmartLitConfig for common issues."""
    result = ConfigValidationResult()

    if not (1 <= config.api.port <= 65535):
        result.errors.append("API port %d is out of range (1-65535)" % config.api.port)
        result.valid = False

    if not (0.0 <= config.ai.temperature <= 2.0):
        result.errors.append("AI temperature %s is out of range (0.0-2.0)" % config.ai.temperature)
        result.valid = False

    if config.ai.max_concurrent < 1:
        result.errors.append("max_concurrent must be >= 1, got %d" % config.ai.max_concurrent)
        result.valid = False

    if config.ai.max_retries < 0:
        result.errors.append("max_retries must be >= 0, got %d" % config.ai.max_retries)
        result.valid = False

    # Validation config checks
    if config.validation.min_file_size_kb < 0:
        result.errors.append("validation.min_file_size_kb must be >= 0")
        result.valid = False

    if not (0.0 <= config.validation.min_printable_ratio <= 1.0):
        result.errors.append("validation.min_printable_ratio must be 0.0-1.0")
        result.valid = False

    # Cleaner config checks
    if not (0.0 <= config.cleaner.blank_page_image_threshold <= 1.0):
        result.errors.append("cleaner.blank_page_image_threshold must be 0.0-1.0")
        result.valid = False

    scan_path = Path(config.scan.scan_dir).expanduser()
    if not scan_path.exists():
        result.warnings.append("Scan directory does not exist: %s" % config.scan.scan_dir)

    db_path = Path(config.database.path)
    if not db_path.parent.exists():
        result.warnings.append("Database parent directory does not exist: %s" % db_path.parent)

    # Phase 4: Classifier config checks
    if not (0.0 <= config.classifier.confidence_threshold <= 1.0):
        result.errors.append("classifier.confidence_threshold must be 0.0-1.0")
        result.valid = False

    # Phase 4: Scheduler config checks
    if config.scheduler.interval_minutes < 1:
        result.errors.append("scheduler.interval_minutes must be >= 1")
        result.valid = False

    if config.scheduler.max_consecutive_errors < 1:
        result.errors.append("scheduler.max_consecutive_errors must be >= 1")
        result.valid = False

    # Phase 4: MinerU enhanced checks
    if config.mineru.max_pages < 1:
        result.errors.append("mineru.max_pages must be >= 1")
        result.valid = False

    if config.mineru.max_file_size_mb < 1:
        result.errors.append("mineru.max_file_size_mb must be >= 1")
        result.valid = False

    # Phase 4: Language detector checks
    if config.language_detector.sample_pages < 1:
        result.errors.append("language_detector.sample_pages must be >= 1")
        result.valid = False

    if not (0.0 <= config.language_detector.min_printable_ratio <= 1.0):
        result.errors.append("language_detector.min_printable_ratio must be 0.0-1.0")
        result.valid = False

    # Phase 4: Webhook URL format check
    for url in config.webhook.urls:
        if not url.startswith(("http://", "https://")):
            result.errors.append("webhook URL must start with http:// or https://: %s" % url)
            result.valid = False

    # Phase 4: Notion database_id format check (if enabled)
    if config.notion_sync.enabled and not config.notion_sync.database_id:
        result.errors.append("notion_sync.database_id is required when notion_sync is enabled")
        result.valid = False

    return result


# --- Multi-environment profiles ---

def load_config(
    path: Path | str = "config.default.yaml",
    profile: str | None = None,
) -> SmartLitConfig:
    """Load configuration from a YAML file, merging with defaults."""
    path = Path(path)

    if path.exists():
        with open(path, encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}
    else:
        raw = {}

    if profile:
        overlay_path = path.with_name("%s.%s.yaml" % (path.stem, profile))
        if overlay_path.exists():
            with open(overlay_path, encoding="utf-8") as f:
                overlay = yaml.safe_load(f) or {}
            raw = _deep_merge(raw, overlay)

    return SmartLitConfig.model_validate(raw)


def _deep_merge(base: dict, overlay: dict) -> dict:
    """Deep-merge overlay into base (overlay wins on conflicts)."""
    result = dict(base)
    for key, value in overlay.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result
