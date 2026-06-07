"""Tests for Phase 2.1 configuration additions."""

import pytest

from smartlit.config import (
    CleanerConfig,
    ConfigValidationResult,
    ReportConfig,
    SmartLitConfig,
    ValidationConfig,
    validate_config,
)


class TestValidationConfig:
    """Test ValidationConfig defaults and fields."""

    def test_defaults(self):
        cfg = ValidationConfig()
        assert cfg.enabled is True
        assert cfg.min_pages == 1
        assert cfg.min_file_size_kb == 10
        assert cfg.text_sample_count == 3
        assert cfg.min_printable_ratio == 0.8

    def test_custom(self):
        cfg = ValidationConfig(min_pages=5, min_file_size_kb=100)
        assert cfg.min_pages == 5
        assert cfg.min_file_size_kb == 100


class TestReportConfig:
    """Test ReportConfig defaults."""

    def test_defaults(self):
        cfg = ReportConfig()
        assert cfg.enabled is True
        assert cfg.output_dir == "conversion_reports"
        assert cfg.save_individual is True
        assert cfg.save_summary is True


class TestEnhancedCleanerConfig:
    """Test new CleanerConfig fields."""

    def test_new_fields_exist(self):
        cfg = CleanerConfig()
        assert cfg.rotation_correction is True
        assert cfg.border_cropping is True
        assert cfg.blank_page_removal is True
        assert cfg.blank_page_image_threshold == 0.03
        assert cfg.border_crop_margin == 0.05
        assert cfg.border_dark_threshold == 0.90
        assert cfg.custom_password_dict is None

    def test_legacy_fields_preserved(self):
        cfg = CleanerConfig()
        assert cfg.enabled is True
        assert cfg.watermark_level == 0
        assert cfg.remove_metadata is True
        assert cfg.output_dir == "cleaned_output"


class TestSmartLitConfigPhase21:
    """Test that SmartLitConfig includes Phase 2.1 sections."""

    def test_has_validation(self):
        cfg = SmartLitConfig()
        assert hasattr(cfg, "validation")
        assert isinstance(cfg.validation, ValidationConfig)

    def test_has_report(self):
        cfg = SmartLitConfig()
        assert hasattr(cfg, "report")
        assert isinstance(cfg.report, ReportConfig)

    def test_cleaner_has_new_fields(self):
        cfg = SmartLitConfig()
        assert hasattr(cfg.cleaner, "border_cropping")
        assert hasattr(cfg.cleaner, "blank_page_removal")
        assert hasattr(cfg.cleaner, "custom_password_dict")


class TestConfigValidationPhase21:
    """Test validation rules for Phase 2.1 config fields."""

    def test_invalid_validation_min_file_size(self):
        cfg = SmartLitConfig()
        cfg.validation.min_file_size_kb = -1
        result = validate_config(cfg)
        assert result.valid is False
        assert any("min_file_size_kb" in e for e in result.errors)

    def test_invalid_printable_ratio(self):
        cfg = SmartLitConfig()
        cfg.validation.min_printable_ratio = 1.5
        result = validate_config(cfg)
        assert result.valid is False
        assert any("min_printable_ratio" in e for e in result.errors)

    def test_invalid_blank_page_threshold(self):
        cfg = SmartLitConfig()
        cfg.cleaner.blank_page_image_threshold = 2.0
        result = validate_config(cfg)
        assert result.valid is False
        assert any("blank_page_image_threshold" in e for e in result.errors)

    def test_valid_phase21_config(self):
        cfg = SmartLitConfig()
        result = validate_config(cfg)
        # May have warnings (scan dir not found), but should be valid
        assert result.valid is True
