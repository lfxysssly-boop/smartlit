"""Explicit Feishu (Lark) Bitable and Docs synchronization."""
from __future__ import annotations

import os
import time
from typing import Any
from urllib.parse import quote

import requests

from smartlit.config import FeishuSyncConfig
from smartlit.models import LiteratureRecord
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.sync.feishu")
_RATE_LIMIT_DELAY = 0.5
_TOKEN_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
_DOC_API = "https://open.feishu.cn/open-apis/docx/v1/documents"
_BITABLE_API = "https://open.feishu.cn/open-apis/bitable/v1/apps"


class FeishuSync:
    """Operate only on the configured destination and report provider errors."""

    def __init__(self, config: FeishuSyncConfig) -> None:
        self.config = config
        self._app_id = config.app_id or os.environ.get(config.app_id_env, "")
        self._app_secret = config.app_secret or os.environ.get(config.app_secret_env, "")
        self._token: str | None = None
        self._token_expires = 0.0
        self._last_request_time = 0.0
        self._sync_count = 0
        self._error_count = 0
        self._last_sync_time: float | None = None

    def _configuration_error(self) -> str | None:
        if not self._app_id.strip() or not self._app_secret.strip():
            return "Feishu requires an app ID and app secret"
        base, table = self.config.bitable_app_token, self.config.bitable_table_id
        if bool((base or "").strip()) != bool((table or "").strip()):
            return "Feishu Bitable requires both the app token and table ID"
        if base and table:
            fields = self.config.bitable_field_map
            if self.config.conflict_resolution == "overwrite" and not fields.get("file_id"):
                return "Feishu Bitable overwrite requires a mapped file_id column"
            if not fields.get("title"):
                return "Feishu Bitable requires a mapped title column"
        return None

    @property
    def configured(self) -> bool:
        return self._configuration_error() is None

    def _rate_limit(self) -> None:
        delay = _RATE_LIMIT_DELAY - (time.monotonic() - self._last_request_time)
        if delay > 0:
            time.sleep(delay)
        self._last_request_time = time.monotonic()

    def _request(self, method: str, url: str, *, authenticated: bool = True, **kwargs: Any) -> dict:
        headers = {"Content-Type": "application/json"}
        if authenticated:
            headers["Authorization"] = f"Bearer {self._get_token()}"
        self._rate_limit()
        response = getattr(requests, method)(
            url, headers=headers, timeout=15, allow_redirects=False, **kwargs,
        )
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Feishu returned HTTP {response.status_code}")
        data = response.json()
        if not isinstance(data, dict) or data.get("code") != 0:
            raise ValueError("Feishu did not confirm the requested operation")
        return data

    def _get_token(self) -> str:
        if self._token and time.monotonic() < self._token_expires:
            return self._token
        if not self._app_id.strip() or not self._app_secret.strip():
            raise ValueError("Feishu application credentials are not configured")
        data = self._request("post", _TOKEN_URL, authenticated=False, json={
            "app_id": self._app_id, "app_secret": self._app_secret,
        })
        token, seconds = data.get("tenant_access_token"), data.get("expire", 7200)
        if not isinstance(token, str) or not token or type(seconds) is not int or seconds < 1:
            raise ValueError("Invalid Feishu token response")
        self._token = token
        self._token_expires = time.monotonic() + seconds - min(300, seconds / 10)
        return token

    def test_connection(self) -> dict[str, Any]:
        """Check app authentication only, not destination write permission."""
        error = self._configuration_error()
        if not error:
            try:
                self._get_token()
            except (requests.RequestException, TypeError, ValueError):
                error = "Feishu authentication failed"
        result: dict[str, Any] = {
            "ok": error is None, "success": error is None, "scope": "authentication",
        }
        if error:
            result["error"] = error
        return result

    def sync(self, record: LiteratureRecord, extracted_data: dict[str, Any] | None = None) -> bool:
        """Write metadata; true means written or already present with configured skip."""
        try:
            error = self._configuration_error()
            if error:
                logger.warning("%s", error)
                self._error_count += 1
                return False
            if self.config.bitable_app_token and self.config.bitable_table_id:
                self._sync_to_bitable(record, extracted_data)
            else:
                self._sync_to_doc(record, extracted_data)
            self._sync_count += 1
            self._last_sync_time = time.time()
            return True
        except (requests.RequestException, TypeError, ValueError) as exc:
            logger.warning("Feishu did not confirm sync (%s)", type(exc).__name__)
            self._error_count += 1
            return False

    @staticmethod
    def _abstract(extracted_data: dict[str, Any] | None) -> str:
        data = extracted_data or {}
        text = data.get("abstract_zh") or data.get("abstract")
        return text if isinstance(text, str) else ""

    def _sync_to_bitable(self, record: LiteratureRecord, extracted_data: dict[str, Any] | None) -> None:
        base = quote(self.config.bitable_app_token or "", safe="")
        table = quote(self.config.bitable_table_id or "", safe="")
        url = f"{_BITABLE_API}/{base}/tables/{table}/records"
        field_map = self.config.bitable_field_map
        values: dict[str, Any] = {
            "title": record.title or "Untitled", "authors": ", ".join(record.authors),
            "year": record.year, "doi": record.doi, "category": record.category,
            "file_id": record.file_id, "abstract": self._abstract(extracted_data)[:500],
        }
        payload = {"fields": {
            field_map[key]: value for key, value in values.items()
            if field_map.get(key) and value not in (None, "")
        }}
        policy = self.config.conflict_resolution
        match_key = "file_id" if field_map.get("file_id") else "title"
        match_value = record.file_id if match_key == "file_id" else record.title
        existing = None
        if policy != "create_new" and match_value:
            existing = self._find_bitable_record(url, field_map[match_key], match_value)
        if existing and policy == "skip":
            return
        if existing:
            result = self._request("put", f"{url}/{quote(existing, safe='')}", json=payload)
        else:
            result = self._request("post", url, json=payload)
        _resource_id(_response_data(result).get("record"), "record_id")

    def _find_bitable_record(self, url: str, field: str, value: str) -> str | None:
        data = _response_data(self._request(
            "post", f"{url}/search", params={"page_size": 2},
            json={"filter": {"conjunction": "and", "conditions": [
                {"field_name": field, "operator": "is", "value": [value]},
            ]}},
        ))
        items = data.get("items")
        # The server can omit an empty items array when total is explicit.
        if items is None and data.get("total") == 0:
            items = []
        if not isinstance(items, list) or len(items) > 1 or data.get("has_more"):
            raise ValueError("Invalid or ambiguous Feishu record lookup")
        return _resource_id(items[0], "record_id") if items else None

    def _sync_to_doc(self, record: LiteratureRecord, extracted_data: dict[str, Any] | None) -> None:
        policy = self.config.conflict_resolution
        raw_id = self.config.doc_token
        marker = f"SmartLit ID: {record.file_id}"
        elements = self._doc_elements(marker, record, extracted_data)
        if raw_id and policy != "create_new":
            doc = quote(raw_id, safe="")
            children = f"{_DOC_API}/{doc}/blocks/{doc}/children"
            managed = self._find_doc_block(children, marker)
            if managed:
                if policy == "skip":
                    return
                result = self._request(
                    "patch", f"{_DOC_API}/{doc}/blocks/{quote(managed, safe='')}",
                    json={"update_text_elements": {"elements": elements}},
                )
                if _resource_id(_response_data(result).get("block"), "block_id") != managed:
                    raise ValueError("Feishu did not return the updated SmartLit block")
                return
            if policy == "overwrite":
                raise ValueError("No matching SmartLit block; existing document was left untouched")
        else:
            result = self._request("post", _DOC_API, json={"title": (record.title or "Untitled")[:300]})
            doc = quote(_resource_id(_response_data(result).get("document"), "document_id"), safe="")
            children = f"{_DOC_API}/{doc}/blocks/{doc}/children"

        # Creating a Docs title does not create or update its content.
        result = self._request("post", children, json={
            "index": 0, "children": [{"block_type": 2, "text": {"elements": elements}}],
        })
        created = _response_data(result).get("children")
        if not isinstance(created, list) or not created:
            raise ValueError("Feishu did not confirm the document body")

    def _find_doc_block(self, children_url: str, marker: str) -> str | None:
        cursor = None
        seen_cursors = set()
        match = None
        for _ in range(20):
            params = {"page_size": 100}
            if cursor:
                params["page_token"] = cursor
            data = _response_data(self._request("get", children_url, params=params))
            items = data.get("items")
            if not isinstance(items, list):
                raise ValueError("Invalid Feishu document-block response")
            for item in items:
                if not isinstance(item, dict) or item.get("block_type") != 2:
                    continue
                parts = (item.get("text") or {}).get("elements") or []
                content = "".join(
                    (part.get("text_run") or {}).get("content", "")
                    for part in parts if isinstance(part, dict)
                )
                if not content or content.splitlines()[0] != marker:
                    continue
                if match is not None:
                    raise ValueError("More than one matching SmartLit block")
                match = _resource_id(item, "block_id")
            if not data.get("has_more"):
                return match
            cursor = data.get("page_token")
            if not isinstance(cursor, str) or not cursor or cursor in seen_cursors:
                raise ValueError("Invalid Feishu block pagination")
            seen_cursors.add(cursor)
        raise ValueError("The configured document is too large for a safe lookup")

    @classmethod
    def _doc_elements(
        cls, marker: str, record: LiteratureRecord, extracted_data: dict[str, Any] | None,
    ) -> list[dict]:
        metadata = [
            ("标题", record.title or "Untitled"), ("作者", ", ".join(record.authors)),
            ("年份", record.year), ("DOI", record.doi), ("分类", record.category),
            ("摘要", cls._abstract(extracted_data)[:1000]),
        ]
        texts = [marker] + [
            f"\n{label}: {str(value)[:1000]}" for label, value in metadata if value not in (None, "")
        ]
        return [{"text_run": {"content": text}} for text in texts]

    def get_status(self) -> dict[str, Any]:
        return {
            "enabled": self.config.enabled,
            "configured": self.configured,
            "mode": "bitable" if self.config.bitable_app_token and self.config.bitable_table_id else "document",
            "sync_count": self._sync_count,
            "error_count": self._error_count,
            "last_sync_time": self._last_sync_time,
        }


def _response_data(response: dict) -> dict:
    data = response.get("data")
    if not isinstance(data, dict):
        raise ValueError("Feishu response lacks the expected data object")
    return data


def _resource_id(value: Any, key: str) -> str:
    if not isinstance(value, dict) or not isinstance(value.get(key), str) or not value[key]:
        raise ValueError(f"Feishu response lacks a {key}")
    return value[key]
