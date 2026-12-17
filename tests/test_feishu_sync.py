"""Tests for Phase 3 T3.4: Feishu sync backend (all mocked)."""
from unittest.mock import patch, MagicMock
from pathlib import Path

import pytest

from smartlit.config import FeishuSyncConfig, SmartLitConfig
from smartlit.models import LiteratureRecord
from smartlit.sync.feishu_sync import FeishuSync
from smartlit.sync import SyncManager


@pytest.fixture
def feishu_config():
    return FeishuSyncConfig(
        enabled=True,
        app_id="test_id",
        app_secret="test_secret",
        conflict_resolution="skip",
    )


@pytest.fixture
def sample_record():
    return LiteratureRecord(
        file_id="feishu1",
        original_path=Path("test.pdf"),
        file_hash="hfeishu1",
        title="Test Paper",
        authors=["Alice", "Bob"],
        year=2023,
        doi="10.1234/test",
        category="science",
    )


class TestFeishuSync:
    def test_init(self, feishu_config):
        fs = FeishuSync(feishu_config)
        assert fs.config.enabled is True
        assert fs._sync_count == 0
        assert fs._error_count == 0

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_get_token(self, mock_post, feishu_config):
        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = {
            "code": 0,
            "tenant_access_token": "t-test-token",
            "expire": 7200,
        }
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp

        fs = FeishuSync(feishu_config)
        token = fs._get_token()
        assert token == "t-test-token"
        assert fs._token == "t-test-token"

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_test_connection_success(self, mock_post, feishu_config):
        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = {
            "code": 0,
            "tenant_access_token": "t-ok",
            "expire": 7200,
        }
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp

        fs = FeishuSync(feishu_config)
        result = fs.test_connection()
        assert result["success"] is True

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_sync_to_bitable(self, mock_post, feishu_config, sample_record):
        feishu_config.bitable_app_token = "app_token"
        feishu_config.bitable_table_id = "table_id"

        # Mock token response
        token_resp = MagicMock(status_code=200)
        token_resp.json.return_value = {"code": 0, "tenant_access_token": "t", "expire": 7200}
        token_resp.raise_for_status = MagicMock()

        # Mock bitable search (no conflict)
        search_resp = MagicMock()
        search_resp.status_code = 200
        search_resp.json.return_value = {"code": 0, "data": {"items": []}}

        # Mock bitable create
        create_resp = MagicMock(status_code=200)
        create_resp.json.return_value = {"code": 0, "data": {"record": {"record_id": "test-row"}}}
        create_resp.raise_for_status = MagicMock()

        mock_post.side_effect = [token_resp, search_resp, create_resp]

        fs = FeishuSync(feishu_config)
        result = fs.sync(sample_record)
        assert result is True
        assert fs._sync_count == 1

    @patch("smartlit.sync.feishu_sync.requests.post")
    @patch("smartlit.sync.feishu_sync.requests.get")
    def test_sync_to_doc_create(self, mock_get, mock_post, feishu_config, sample_record):
        feishu_config.doc_token = None  # force create

        # Mock token
        token_resp = MagicMock(status_code=200)
        token_resp.json.return_value = {"code": 0, "tenant_access_token": "t", "expire": 7200}
        token_resp.raise_for_status = MagicMock()

        # Mock doc create
        doc_resp = MagicMock(status_code=200)
        doc_resp.json.return_value = {"code": 0, "data": {"document": {"document_id": "doc-1"}}}
        body_resp = MagicMock(status_code=200)
        body_resp.json.return_value = {"code": 0, "data": {"children": [{"block_id": "body-1"}]}}

        mock_post.side_effect = [token_resp, doc_resp, body_resp]

        fs = FeishuSync(feishu_config)
        result = fs.sync(sample_record)
        assert result is True

    def test_get_status(self, feishu_config):
        fs = FeishuSync(feishu_config)
        status = fs.get_status()
        assert "enabled" in status
        assert "sync_count" in status
        assert "error_count" in status


class TestSyncManagerFeishu:
    def test_feishu_registered_when_enabled(self):
        config = SmartLitConfig()
        config.feishu_sync.enabled = True
        config.feishu_sync.app_id = "test"
        config.feishu_sync.app_secret = "test"
        manager = SyncManager(config)
        assert manager._feishu_sync is not None

    def test_feishu_not_registered_when_disabled(self):
        config = SmartLitConfig()
        config.feishu_sync.enabled = False
        manager = SyncManager(config)
        assert manager._feishu_sync is None

    def test_get_status_includes_feishu(self):
        config = SmartLitConfig()
        config.feishu_sync.enabled = False
        manager = SyncManager(config)
        status = manager.get_status()
        assert "feishu" in status
