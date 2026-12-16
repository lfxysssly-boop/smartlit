"""Explicit literature-record synchronization to a Notion database."""
from __future__ import annotations

import os
import time
from typing import Any
from urllib.parse import quote

import requests

from smartlit.config import NotionSyncConfig
from smartlit.models import LiteratureRecord
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.sync.notion")
_RATE_LIMIT_DELAY = 0.35


class NotionSync:
    """Legacy database adapter (Notion API 2022-06-28, single data source)."""

    API_BASE = "https://api.notion.com/v1"
    API_VERSION = "2022-06-28"

    def __init__(self, config: NotionSyncConfig) -> None:
        self.config = config
        self._token = config.api_token or os.environ.get(config.api_token_env)
        self._last_request_time = 0.0

    @property
    def configured(self) -> bool:
        return bool((self._token or "").strip() and (self.config.database_id or "").strip())

    def _get_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Notion-Version": self.API_VERSION,
        }

    def _rate_limit(self) -> None:
        delay = _RATE_LIMIT_DELAY - (time.monotonic() - self._last_request_time)
        if delay > 0:
            time.sleep(delay)
        self._last_request_time = time.monotonic()

    @property
    def _database_url(self) -> str:
        return f"{self.API_BASE}/databases/{quote(self.config.database_id or '', safe='')}"

    def _request(self, method: str, url: str, **kwargs: Any) -> dict:
        self._rate_limit()
        response = getattr(requests, method)(
            url, headers=self._get_headers(), timeout=15, allow_redirects=False, **kwargs,
        )
        if not 200 <= response.status_code < 300:
            raise ValueError(f"Notion returned HTTP {response.status_code}")
        data = response.json()
        if not isinstance(data, dict) or data.get("object") == "error":
            raise ValueError("Unexpected Notion response")
        return data

    def sync(self, record: LiteratureRecord, extracted_data: dict[str, Any] | None = None) -> bool:
        """Create only after a successful empty lookup; otherwise update one match."""
        if not self.configured:
            logger.warning("Notion requires an API token and database ID")
            return False
        try:
            properties = self._build_properties(record, extracted_data)
            existing = self._find_existing(record.file_id)
            if existing is None:
                result = self._request("post", f"{self.API_BASE}/pages", json={
                    "parent": {"database_id": self.config.database_id}, "properties": properties,
                })
            else:
                result = self._request(
                    "patch", f"{self.API_BASE}/pages/{quote(existing, safe='')}",
                    json={"properties": properties},
                )
            return isinstance(result.get("id"), str) and bool(result["id"])
        except (requests.RequestException, TypeError, ValueError) as exc:
            # Provider URLs, headers and bodies may contain private data.
            logger.warning("Notion did not confirm sync (%s)", type(exc).__name__)
            return False

    def test_connection(self) -> dict[str, Any]:
        """Check database read access, not whether write permissions are granted."""
        scope = "database_read"
        if not self.configured:
            return {"ok": False, "scope": scope, "error": "Notion requires an API token and database ID"}
        try:
            data = self._request("get", self._database_url)
            title = data.get("title")
            if not isinstance(title, list):
                return {"ok": False, "scope": scope, "error": "Invalid Notion database response"}
            text = "".join(str(part.get("plain_text", "")) for part in title if isinstance(part, dict))
            return {"ok": True, "scope": scope, "database_title": text}
        except (requests.RequestException, TypeError, ValueError):
            return {"ok": False, "scope": scope, "error": "Notion database read failed"}

    def _build_properties(
        self, record: LiteratureRecord, extracted_data: dict[str, Any] | None,
    ) -> dict[str, Any]:
        def text(value: str) -> dict:
            return {"rich_text": [{"text": {"content": value[:2000]}}]}

        fields = self.config.sync_fields
        props: dict[str, Any] = {}
        if "title" in fields:
            props["Title"] = {"title": [{"text": {"content": (record.title or "Untitled")[:2000]}}]}
        if "authors" in fields and record.authors:
            props["Authors"] = text(", ".join(record.authors))
        if "year" in fields and record.year is not None:
            props["Year"] = {"number": record.year}
        if "doi" in fields and record.doi:
            props["DOI"] = text(record.doi)
        if "category" in fields and record.category:
            props["Category"] = {"select": {"name": record.category}}
        abstract = (extracted_data or {}).get("abstract_zh")
        if "abstract" in fields and isinstance(abstract, str) and abstract:
            props["Abstract"] = text(abstract)
        if "research_tags" in fields and record.research_tags:
            props["Research Tags"] = {"multi_select": [{"name": tag} for tag in record.research_tags[:10]]}
        if "quality_score" in fields and record.quality_score is not None:
            props["Quality Score"] = {"number": record.quality_score}
        if "needs_review" in fields:
            props["Needs Review"] = {"checkbox": record.needs_review}
        props["file_id"] = text(record.file_id)
        return props

    def _find_existing(self, file_id: str) -> str | None:
        data = self._request("post", f"{self._database_url}/query", json={
            "filter": {"property": "file_id", "rich_text": {"equals": file_id}},
            "page_size": 2,
        })
        results = data.get("results")
        if not isinstance(results, list) or data.get("has_more") or len(results) > 1:
            raise ValueError("Invalid or ambiguous Notion lookup")
        if not results:
            return None
        row = results[0]
        if (not isinstance(row, dict) or row.get("object", "page") != "page"
                or not isinstance(row.get("id"), str) or not row["id"]):
            raise ValueError("Notion lookup did not return a page ID")
        return row["id"]
