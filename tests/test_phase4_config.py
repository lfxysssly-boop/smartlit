"""Tests for Phase 4 configuration enhancements (Phase 4 T4.5)."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from smartlit.config import (
    SmartLitConfig,
    SchedulerConfig,
    ClassifierConfig,
    NotionSyncConfig,
    WebhookConfig,
    validate_config,
    load_config,
)


class TestSchedulerConfig:
    def test_defaults(self):
        cfg = SchedulerConfig()
        assert cfg.enabled is False
        assert cfg.interval_minutes == 60
        assert cfg.scan_on_startup is False
        assert cfg.max_consecutive_errors == 5


class TestClassifierConfig:
    def test_defaults(self):
        cfg = ClassifierConfig()
        assert cfg.enabled is True
        assert cfg.use_llm is True
        assert cfg.confidence_threshold == 0.7
        assert cfg.fallback_to_rules is True
        assert len(cfg.categories) >= 14

    def test_custom_categories(self):
        cfg = ClassifierConfig(categories=["science", "art"])
        assert cfg.categories == ["science", "art"]


class TestNotionSyncConfig:
    def test_defaults(self):
        cfg = NotionSyncConfig()
        assert cfg.enabled is False
        assert cfg.api_token is None
        assert cfg.api_token_env == "NOTION_API_TOKEN"
        assert "title" in cfg.sync_fields
        assert "category" in cfg.sync_fields


class TestWebhookConfig:
    def test_defaults(self):
        cfg = WebhookConfig()
        assert cfg.enabled is False
        assert cfg.urls == []
        assert "completed" in cfg.events
        assert "failed" in cfg.events
        assert cfg.secret is None


class TestSmartLitConfigPhase4:
    def test_has_phase4_fields(self):
        cfg = SmartLitConfig()
        assert hasattr(cfg, 'scheduler')
        assert hasattr(cfg, 'classifier')
        assert hasattr(cfg, 'notion_sync')
        assert hasattr(cfg, 'webhook')
        assert isinstance(cfg.scheduler, SchedulerConfig)
        assert isinstance(cfg.classifier, ClassifierConfig)

    def test_load_config_with_phase4(self):
        cfg = load_config("config.default.yaml")
        assert cfg.scheduler.interval_minutes == 60
        assert cfg.classifier.confidence_threshold == 0.7
        assert cfg.notion_sync.enabled is False


class TestValidationPhase4:
    def test_classifier_threshold_range(self):
        cfg = SmartLitConfig()
        cfg.classifier.confidence_threshold = 1.5
        result = validate_config(cfg)
        assert not result.valid
        assert any("confidence_threshold" in e for e in result.errors)

    def test_scheduler_interval_minimum(self):
        cfg = SmartLitConfig()
        cfg.scheduler.interval_minutes = 0
        result = validate_config(cfg)
        assert not result.valid
        assert any("interval_minutes" in e for e in result.errors)

    def test_scheduler_consecutive_errors_minimum(self):
        cfg = SmartLitConfig()
        cfg.scheduler.max_consecutive_errors = 0
        result = validate_config(cfg)
        assert not result.valid

    def test_webhook_url_format(self):
        cfg = SmartLitConfig()
        cfg.webhook.urls = ["ftp://bad-url.com"]
        result = validate_config(cfg)
        assert not result.valid
        assert any("webhook URL" in e for e in result.errors)

    def test_webhook_valid_url(self):
        cfg = SmartLitConfig()
        cfg.webhook.urls = ["https://hooks.example.com/smartlit"]
        result = validate_config(cfg)
        url_errors = [e for e in result.errors if "webhook URL" in e]
        assert len(url_errors) == 0

    def test_notion_requires_database_id_when_enabled(self):
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = True
        cfg.notion_sync.database_id = None
        result = validate_config(cfg)
        assert not result.valid

    def test_mineru_max_pages_positive(self):
        cfg = SmartLitConfig()
        cfg.mineru.max_pages = 0
        result = validate_config(cfg)
        assert not result.valid

    def test_language_detector_sample_pages(self):
        cfg = SmartLitConfig()
        cfg.language_detector.sample_pages = 0
        result = validate_config(cfg)
        assert not result.valid

    def test_valid_config_passes(self):
        cfg = SmartLitConfig()
        result = validate_config(cfg)
        assert result.valid
        assert len(result.errors) == 0


class TestEnvVarsPhase4:
    def test_scheduler_env_vars(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_SCHEDULER_ENABLED", "true")
        cfg = SmartLitConfig()
        assert cfg.scheduler.enabled is True

    def test_classifier_env_vars(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_CLASSIFIER_USE_LLM", "false")
        cfg = SmartLitConfig()
        assert cfg.classifier.use_llm is False

    def test_interval_env_var(self, monkeypatch):
        monkeypatch.setenv("SMARTLIT_SCHEDULER_INTERVAL", "30")
        cfg = SmartLitConfig()
        assert cfg.scheduler.interval_minutes == 30
