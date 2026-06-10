"""Feishu (Lark) sync backend for SmartLit (Phase 3 T3.4).

Syncs literature records to Feishu via Open Platform API.
Supports document writing and bitable (multi-dimensional table) writing.
Uses tenant_access_token authentication.
"""
from __future__ import annotations

import os
import time
from typing import Any, Optional

import requests

from smartlit.config import FeishuSyncConfig
from smartlit.models import LiteratureRecord
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.sync.feishu")

_RATE_LIMIT_DELAY = 0.5  # seconds between requests
_TOKEN_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
_DOC_API = "https://open.feishu.cn/open-apis/docx/v1/documents"
_BITABLE_API = "https://open.feishu.cn/open-apis/bitable/v1/apps"


class FeishuSync:
    """Sync records to Feishu (Lark) via Open Platform API.

    Supports:
    - tenant_access_token authentication
    - Document creation and update
    - Bitable (multi-dimensional table) record writing
    - Conflict detection (skip/overwrite/create_new)
    """

    def __init__(self, config: FeishuSyncConfig) -> None:
        self.config = config
        self._app_id: str = config.app_id or os.environ.get(config.app_id_env, "")
        self._app_secret: str = config.app_secret or os.environ.get(config.app_secret_env, "")
        self._token: str | None = None
        self._token_expires: float = 0.0
        self._last_request_time = 0.0
        self._sync_count = 0
        self._error_count = 0
        self._last_sync_time: float | None = None

    def _get_token(self) -> str:
        """Get or refresh tenant_access_token."""
        if self._token and time.time() < self._token_expires:
            return self._token

        resp = requests.post(_TOKEN_URL, json={
            "app_id": self._app_id,
            "app_secret": self._app_secret,
        }, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        if data.get("code") != 0:
            raise RuntimeError(f"Feishu token error: {data.get('msg', 'unknown')}")

        self._token = data["tenant_access_token"]
        self._token_expires = time.time() + data.get("expire", 7200) - 300
        logger.info("Feishu token refreshed, expires in %ds", data.get("expire", 7200))
        return self._token

    def _get_headers(self) -> dict[str, str]:
        token = self._get_token()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def _rate_limit(self) -> None:
        elapsed = time.time() - self._last_request_time
        if elapsed < _RATE_LIMIT_DELAY:
            time.sleep(_RATE_LIMIT_DELAY - elapsed)
        self._last_request_time = time.time()

    def test_connection(self) -> dict[str, Any]:
        """Test Feishu API connectivity."""
        try:
            token = self._get_token()
            return {"success": True, "message": "Connected", "has_token": bool(token)}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def sync(
        self,
        record: LiteratureRecord,
        extracted_data: dict[str, Any] | None = None,
    ) -> bool:
        """Sync a record to Feishu.

        Writes to bitable if configured, otherwise creates a document.

        Returns True on success.
        """
        try:
            self._rate_limit()

            if self.config.bitable_app_token and self.config.bitable_table_id:
                success = self._sync_to_bitable(record, extracted_data)
            else:
                success = self._sync_to_doc(record, extracted_data)

            if success:
                self._sync_count += 1
                self._last_sync_time = time.time()
            return success
        except Exception as e:
            logger.error("Feishu sync failed for %s: %s", record.file_id, e)
            self._error_count += 1
            return False

    def _sync_to_doc(
        self,
        record: LiteratureRecord,
        extracted_data: dict[str, Any] | None = None,
    ) -> bool:
        """Create or update a Feishu document for the record."""
        title = record.title or "Untitled"
        conflict = self._check_conflict(title)

        if conflict == "skip":
            logger.info("Skipping existing doc: %s", title)
            return True

        doc_body = self._build_doc_body(record, extracted_data)

        if conflict == "overwrite" and hasattr(self, "_existing_doc_token"):
            return self._update_doc(self._existing_doc_token, doc_body)

        # create_new or no conflict
        return self._create_doc(title, doc_body)

    def _sync_to_bitable(
        self,
        record: LiteratureRecord,
        extracted_data: dict[str, Any] | None = None,
    ) -> bool:
        """Write a record to Feishu bitable (multi-dimensional table)."""
        url = f"{_BITABLE_API}/{self.config.bitable_app_token}/tables/{self.config.bitable_table_id}/records"
        fmap = self.config.bitable_field_map
        fields = {
            fmap["title"]: record.title or "Untitled",
            fmap["authors"]: ", ".join(record.authors) if record.authors else "",
            fmap["year"]: record.year,
            fmap["doi"]: record.doi or "",
            fmap["category"]: record.category or "",
        }
        if extracted_data:
            if "abstract" in extracted_data:
                fields[fmap["abstract"]] = extracted_data["abstract"][:500]

        conflict = self._check_bitable_conflict(record.title or "")
        if conflict == "skip":
            logger.info("Skipping existing bitable record: %s", record.title)
            return True

        payload = {"fields": fields}
        resp = requests.post(url, headers=self._get_headers(), json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        if data.get("code") != 0:
            logger.error("Bitable write error: %s", data.get("msg"))
            return False

        logger.info("Bitable record created: %s", record.title)
        return True

    def _check_conflict(self, title: str) -> str:
        """Check if a document with the same title exists.

        Returns conflict_resolution strategy: skip/overwrite/create_new.
        """
        if not self.config.doc_token:
            return "create_new"

        try:
            self._rate_limit()
            url = f"{_DOC_API}/{self.config.doc_token}"
            resp = requests.get(url, headers=self._get_headers(), timeout=10)
            if resp.status_code == 200:
                self._existing_doc_token = self.config.doc_token
                return self.config.conflict_resolution
        except Exception:
            pass

        return "create_new"

    def _check_bitable_conflict(self, title: str) -> str:
        """Check for duplicate records in bitable by title."""
        if not title or self.config.conflict_resolution == "create_new":
            return "create_new"

        try:
            self._rate_limit()
            url = f"{_BITABLE_API}/{self.config.bitable_app_token}/tables/{self.config.bitable_table_id}/records/search"
            payload = {
                "filter": {
                    "conjunction": "and",
                    "conditions": [{
                        "field_name": self.config.bitable_field_map["title"],
                        "operator": "is",
                        "value": [title],
                    }],
                },
            }
            resp = requests.post(url, headers=self._get_headers(), json=payload, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                items = data.get("data", {}).get("items", [])
                if items:
                    return self.config.conflict_resolution
        except Exception:
            pass

        return "create_new"

    def _create_doc(self, title: str, body: dict) -> bool:
        """Create a new Feishu document."""
        payload = {"title": title, "body": body}
        resp = requests.post(_DOC_API, headers=self._get_headers(), json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != 0:
            logger.error("Doc creation error: %s", data.get("msg"))
            return False
        logger.info("Feishu doc created: %s", title)
        return True

    def _update_doc(self, doc_token: str, body: dict) -> bool:
        """Update an existing Feishu document."""
        url = f"{_DOC_API}/{doc_token}"
        resp = requests.patch(url, headers=self._get_headers(), json=body, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != 0:
            logger.error("Doc update error: %s", data.get("msg"))
            return False
        logger.info("Feishu doc updated: %s", doc_token)
        return True

    def _build_doc_body(
        self,
        record: LiteratureRecord,
        extracted_data: dict[str, Any] | None = None,
    ) -> dict:
        """Build Feishu document body content."""
        blocks = []
        blocks.append({
            "block_type": 2,  # text
            "text": {"elements": [{"text_run": {"content": f"标题: {record.title or 'Untitled'}"}}]},
        })
        if record.authors:
            blocks.append({
                "block_type": 2,
                "text": {"elements": [{"text_run": {"content": f"作者: {', '.join(record.authors)}"}}]},
            })
        if record.year:
            blocks.append({
                "block_type": 2,
                "text": {"elements": [{"text_run": {"content": f"年份: {record.year}"}}]},
            })
        if record.doi:
            blocks.append({
                "block_type": 2,
                "text": {"elements": [{"text_run": {"content": f"DOI: {record.doi}"}}]},
            })
        if extracted_data and "abstract" in extracted_data:
            blocks.append({
                "block_type": 2,
                "text": {"elements": [{"text_run": {"content": f"摘要: {extracted_data['abstract'][:1000]}"}}]},
            })
        return {"children": blocks}

    def get_status(self) -> dict[str, Any]:
        """Return sync status info."""
        return {
            "enabled": self.config.enabled,
            "sync_count": self._sync_count,
            "error_count": self._error_count,
            "last_sync_time": self._last_sync_time,
            "has_token": self._token is not None,
        }
