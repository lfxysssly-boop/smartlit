"""Tests for smartlit.sync (Phase 4 T4.4)."""
from __future__ import annotations

import json
import hmac
import hashlib
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from smartlit.config import NotionSyncConfig, WebhookConfig, SmartLitConfig
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.sync import SyncManager
from smartlit.sync.notion_sync import NotionSync
from smartlit.sync.webhook import WebhookNotifier


def _make_record(**kwargs) -> LiteratureRecord:
    defaults = {
        "file_id": "test-001",
        "original_path": Path("/test/paper.pdf"),
        "file_hash": "abc123",
        "title": "Test Paper",
        "authors": ["Author A"],
        "year": 2024,
        "status": ProcessingStatus.COMPLETED,
    }
    defaults.update(kwargs)
    return LiteratureRecord(**defaults)


class TestNotionSyncConfig:
    def test_default_config(self):
        cfg = NotionSyncConfig()
        assert cfg.enabled is False
        assert cfg.api_token_env == "NOTION_API_TOKEN"
        assert "title" in cfg.sync_fields

    def test_required_database_id_when_enabled(self):
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = True
        cfg.notion_sync.database_id = None
        from smartlit.config import validate_config
        result = validate_config(cfg)
        assert not result.valid
        assert any("database_id" in e for e in result.errors)


class TestWebhookConfig:
    def test_default_config(self):
        cfg = WebhookConfig()
        assert cfg.enabled is False
        assert cfg.urls == []
        assert "completed" in cfg.events

    def test_url_validation(self):
        cfg = SmartLitConfig()
        cfg.webhook.urls = ["not-a-url"]
        from smartlit.config import validate_config
        result = validate_config(cfg)
        assert not result.valid
        assert any("webhook URL" in e for e in result.errors)

    def test_valid_url_passes(self):
        cfg = SmartLitConfig()
        cfg.webhook.urls = ["https://example.com/hook"]
        from smartlit.config import validate_config
        result = validate_config(cfg)
        # No webhook URL errors
        assert not any("webhook URL" in e for e in result.errors)


class TestNotionSync:
    def test_no_token_returns_false(self):
        cfg = NotionSyncConfig(api_token=None)
        sync = NotionSync(cfg)
        with patch.dict("os.environ", {}, clear=True):
            record = _make_record()
            assert sync.sync(record) is False

    def test_no_database_id_returns_false(self):
        cfg = NotionSyncConfig(api_token="test-token", database_id=None)
        sync = NotionSync(cfg)
        record = _make_record()
        assert sync.sync(record) is False

    def test_build_properties(self):
        cfg = NotionSyncConfig(
            api_token="test", database_id="db-123",
            sync_fields=["title", "authors", "year", "doi", "category", "abstract"],
        )
        sync = NotionSync(cfg)
        record = _make_record(category="medical")
        props = sync._build_properties(record, {"abstract_zh": "Test abstract"})
        assert "Title" in props
        assert "Authors" in props
        assert "Year" in props
        assert "Category" in props
        assert props["Category"]["select"]["name"] == "medical"

    def test_test_connection_no_token(self):
        cfg = NotionSyncConfig(api_token=None)
        sync = NotionSync(cfg)
        result = sync.test_connection()
        assert result["ok"] is False


class TestWebhookNotifier:
    def test_disabled_returns_true(self):
        cfg = WebhookConfig(enabled=False)
        notifier = WebhookNotifier(cfg)
        record = _make_record()
        assert notifier.notify("completed", record) is True

    def test_event_not_subscribed(self):
        cfg = WebhookConfig(enabled=True, events=["completed"])
        notifier = WebhookNotifier(cfg)
        record = _make_record()
        assert notifier.notify("failed", record) is True

    def test_no_urls(self):
        cfg = WebhookConfig(enabled=True, urls=[], events=["completed"])
        notifier = WebhookNotifier(cfg)
        record = _make_record()
        assert notifier.notify("completed", record) is True

    @patch("smartlit.sync.webhook.requests.post")
    def test_send_success(self, mock_post):
        mock_post.return_value = MagicMock(status_code=200)
        cfg = WebhookConfig(
            enabled=True,
            urls=["https://example.com/hook"],
            events=["completed"],
        )
        notifier = WebhookNotifier(cfg)
        record = _make_record()
        result = notifier.notify("completed", record)
        assert result is True
        mock_post.assert_called_once()

    @patch("smartlit.sync.webhook.requests.post")
    def test_send_with_hmac(self, mock_post):
        mock_post.return_value = MagicMock(status_code=200)
        cfg = WebhookConfig(
            enabled=True,
            urls=["https://example.com/hook"],
            events=["completed"],
            secret="my-secret",
        )
        notifier = WebhookNotifier(cfg)
        record = _make_record()
        notifier.notify("completed", record)
        call_kwargs = mock_post.call_args
        headers = call_kwargs[1]["headers"] if "headers" in call_kwargs[1] else call_kwargs.kwargs.get("headers", {})
        assert "X-SmartLit-Signature" in headers

    @patch("smartlit.sync.webhook.requests.post")
    def test_send_failure_returns_false(self, mock_post):
        mock_post.side_effect = Exception("connection refused")
        cfg = WebhookConfig(
            enabled=True,
            urls=["https://example.com/hook"],
            events=["completed"],
        )
        notifier = WebhookNotifier(cfg)
        record = _make_record()
        result = notifier.notify("completed", record)
        assert result is False

    def test_build_payload(self):
        cfg = WebhookConfig()
        notifier = WebhookNotifier(cfg)
        record = _make_record(category="science")
        payload = notifier._build_payload("completed", record, None, None)
        assert payload["event"] == "completed"
        assert payload["source"] == "smartlit"
        assert payload["record"]["title"] == "Test Paper"

    def test_stats(self):
        cfg = WebhookConfig()
        notifier = WebhookNotifier(cfg)
        stats = notifier.get_stats()
        assert stats["sent"] == 0
        assert stats["failed"] == 0


class TestSyncManager:
    def test_no_targets(self):
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = False
        cfg.webhook.enabled = False
        manager = SyncManager(cfg)
        assert manager.has_targets is False

    def test_status(self):
        cfg = SmartLitConfig()
        manager = SyncManager(cfg)
        status = manager.get_status()
        assert "notion" in status
        assert "webhook" in status

    def test_test_connections_empty(self):
        cfg = SmartLitConfig()
        cfg.notion_sync.enabled = False
        cfg.webhook.enabled = False
        manager = SyncManager(cfg)
        results = manager.test_connections()
        assert results == {}
