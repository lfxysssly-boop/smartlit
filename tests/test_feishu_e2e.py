"""Tests for P1.5: Feishu sync end-to-end verification (all mocked)."""
from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from smartlit.config import FeishuSyncConfig
from smartlit.models import LiteratureRecord
from smartlit.sync.feishu_sync import FeishuSync


def _make_record(**kwargs):
    defaults = {
        "file_id": "test1",
        "original_path": Path("test.pdf"),
        "file_hash": "h1",
        "title": "Test Paper",
        "authors": ["Alice"],
        "year": 2024,
    }
    defaults.update(kwargs)
    return LiteratureRecord(**defaults)


def _mock_token_resp(token="t-test", expire=7200):
    resp = MagicMock()
    resp.json.return_value = {"code": 0, "tenant_access_token": token, "expire": expire}
    resp.raise_for_status = MagicMock()
    return resp


class TestFeishuConflictStrategies:
    """Verify three conflict strategies work end-to-end."""

    @patch("smartlit.sync.feishu_sync.requests.get")
    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_skip_strategy_skips_existing(self, mock_post, mock_get):
        config = FeishuSyncConfig(
            enabled=True, app_id="id", app_secret="sec",
            doc_token="existing_doc",
            conflict_resolution="skip",
        )
        token_resp = _mock_token_resp()
        mock_post.return_value = token_resp
        get_resp = MagicMock()
        get_resp.status_code = 200
        mock_get.return_value = get_resp

        fs = FeishuSync(config)
        conflict = fs._check_conflict("Test Paper")
        assert conflict == "skip"

    @patch("smartlit.sync.feishu_sync.requests.post")
    @patch("smartlit.sync.feishu_sync.requests.get")
    def test_overwrite_strategy_updates_doc(self, mock_get, mock_post):
        config = FeishuSyncConfig(
            enabled=True, app_id="id", app_secret="sec",
            doc_token="existing_doc",
            conflict_resolution="overwrite",
        )
        token_resp = _mock_token_resp()
        get_resp = MagicMock()
        get_resp.status_code = 200
        mock_post.return_value = token_resp
        mock_get.return_value = get_resp

        fs = FeishuSync(config)
        conflict = fs._check_conflict("Test Paper")
        assert conflict == "overwrite"

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_create_new_when_no_doc_token(self, mock_post):
        config = FeishuSyncConfig(
            enabled=True, app_id="id", app_secret="sec",
            doc_token=None,
            conflict_resolution="skip",
        )
        mock_post.return_value = _mock_token_resp()
        fs = FeishuSync(config)
        conflict = fs._check_conflict("Test Paper")
        assert conflict == "create_new"


class TestFeishuTokenRefresh:
    """Verify token expiry and auto-refresh."""

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_token_auto_refresh_on_expiry(self, mock_post):
        config = FeishuSyncConfig(enabled=True, app_id="id", app_secret="sec")
        mock_post.return_value = _mock_token_resp(token="t-new", expire=7200)

        fs = FeishuSync(config)
        # Get initial token
        t1 = fs._get_token()
        assert t1 == "t-new"

        # Force expiry
        fs._token_expires = time.time() - 1
        mock_post.return_value = _mock_token_resp(token="t-refreshed", expire=7200)
        t2 = fs._get_token()
        assert t2 == "t-refreshed"
        assert mock_post.call_count == 2

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_token_cached_when_valid(self, mock_post):
        config = FeishuSyncConfig(enabled=True, app_id="id", app_secret="sec")
        mock_post.return_value = _mock_token_resp()

        fs = FeishuSync(config)
        fs._get_token()
        fs._get_token()
        # Should only call API once (cached)
        assert mock_post.call_count == 1


class TestFeishuErrorIsolation:
    """Verify errors in one sync don't affect others."""

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_sync_error_increments_count(self, mock_post):
        config = FeishuSyncConfig(enabled=True, app_id="id", app_secret="sec")
        mock_post.side_effect = Exception("Network error")

        fs = FeishuSync(config)
        result = fs.sync(_make_record())
        assert result is False
        assert fs._error_count == 1
        assert fs._sync_count == 0

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_successful_sync_after_error(self, mock_post):
        config = FeishuSyncConfig(
            enabled=True, app_id="id", app_secret="sec",
            doc_token=None,
        )
        # First call fails, second succeeds
        error_resp = MagicMock()
        error_resp.raise_for_status.side_effect = Exception("Timeout")
        success_resp = _mock_token_resp()
        doc_resp = MagicMock()
        doc_resp.json.return_value = {"code": 0}
        doc_resp.raise_for_status = MagicMock()

        mock_post.side_effect = [error_resp, success_resp, doc_resp]

        fs = FeishuSync(config)
        r1 = fs.sync(_make_record(file_id="f1"))
        assert r1 is False
        r2 = fs.sync(_make_record(file_id="f2"))
        assert r2 is True
        assert fs._error_count == 1
        assert fs._sync_count == 1


class TestFeishuBitableSync:
    """Verify bitable write flow with conflict detection."""

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_bitable_create_no_conflict(self, mock_post):
        config = FeishuSyncConfig(
            enabled=True, app_id="id", app_secret="sec",
            bitable_app_token="app", bitable_table_id="tbl",
            conflict_resolution="skip",
        )
        token_resp = _mock_token_resp()
        search_resp = MagicMock()
        search_resp.status_code = 200
        search_resp.json.return_value = {"data": {"items": []}}
        create_resp = MagicMock()
        create_resp.json.return_value = {"code": 0}
        create_resp.raise_for_status = MagicMock()
        mock_post.side_effect = [token_resp, search_resp, create_resp]

        fs = FeishuSync(config)
        result = fs.sync(_make_record())
        assert result is True
        assert fs._sync_count == 1

    @patch("smartlit.sync.feishu_sync.requests.post")
    def test_bitable_skip_on_conflict(self, mock_post):
        config = FeishuSyncConfig(
            enabled=True, app_id="id", app_secret="sec",
            bitable_app_token="app", bitable_table_id="tbl",
            conflict_resolution="skip",
        )
        token_resp = _mock_token_resp()
        search_resp = MagicMock()
        search_resp.status_code = 200
        search_resp.json.return_value = {"data": {"items": [{"id": "existing"}]}}
        mock_post.side_effect = [token_resp, search_resp]

        fs = FeishuSync(config)
        result = fs.sync(_make_record())
        assert result is True  # skip counts as success
        assert fs._sync_count == 1
