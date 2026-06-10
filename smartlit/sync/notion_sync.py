"""Notion database sync for SmartLit (Phase 4 T4.4).

Syncs literature records to a Notion database using the Notion API (requests).
Handles field mapping, rate limiting, and error recovery.
"""
from __future__ import annotations

import os
import time
from typing import Any, Optional

import requests

from smartlit.config import NotionSyncConfig
from smartlit.models import LiteratureRecord
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.sync.notion")

# Notion API limits: 3 requests/second
_RATE_LIMIT_DELAY = 0.35  # seconds between requests


class NotionSync:
    """Sync records to a Notion database.

    Uses Notion API v2022-06-28 with plain requests (no SDK dependency).
    """

    API_BASE = "https://api.notion.com/v1"
    API_VERSION = "2022-06-28"

    def __init__(self, config: NotionSyncConfig) -> None:
        self.config = config
        self._token: str | None = config.api_token or os.environ.get(config.api_token_env)
        self._last_request_time = 0.0

    def _get_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Notion-Version": self.API_VERSION,
        }

    def _rate_limit(self) -> None:
        """Enforce rate limiting between API calls."""
        elapsed = time.time() - self._last_request_time
        if elapsed < _RATE_LIMIT_DELAY:
            time.sleep(_RATE_LIMIT_DELAY - elapsed)
        self._last_request_time = time.time()

    def sync(
        self,
        record: LiteratureRecord,
        extracted_data: dict[str, Any] | None = None,
    ) -> bool:
        """Sync a record to the Notion database.

        Creates or updates a page in the configured database.

        Args:
            record: Literature record to sync
            extracted_data: Optional AI-extracted data

        Returns:
            True if synced successfully, False otherwise
        """
        if not self._token:
            logger.warning("Notion API token not configured")
            return False

        if not self.config.database_id:
            logger.warning("Notion database_id not configured")
            return False

        properties = self._build_properties(record, extracted_data)

        # Search for existing page by file_id
        existing_id = self._find_existing(record.file_id)

        if existing_id:
            return self._update_page(existing_id, properties)
        else:
            return self._create_page(properties, record.file_id)

    def test_connection(self) -> dict[str, Any]:
        """Test Notion API connectivity."""
        if not self._token:
            return {"ok": False, "error": "API token not set"}

        try:
            self._rate_limit()
            resp = requests.get(
                f"{self.API_BASE}/databases/{self.config.database_id}",
                headers=self._get_headers(),
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json()
                return {"ok": True, "database_title": data.get("title", [{}])[0].get("plain_text", "")}
            return {"ok": False, "error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _build_properties(
        self,
        record: LiteratureRecord,
        extracted_data: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Map LiteratureRecord to Notion page properties."""
        props: dict[str, Any] = {}
        fields = self.config.sync_fields

        if "title" in fields and record.title:
            props["Title"] = {"title": [{"text": {"content": record.title}}]}

        if "authors" in fields and record.authors:
            props["Authors"] = {"rich_text": [{"text": {"content": ", ".join(record.authors)}}]}

        if "year" in fields and record.year:
            props["Year"] = {"number": record.year}

        if "doi" in fields and record.doi:
            props["DOI"] = {"rich_text": [{"text": {"content": record.doi}}]}

        if "category" in fields and record.category:
            props["Category"] = {"select": {"name": record.category}}

        if "abstract" in fields and extracted_data and extracted_data.get("abstract_zh"):
            props["Abstract"] = {"rich_text": [{"text": {"content": extracted_data["abstract_zh"][:2000]}}]}

        if "research_tags" in fields and hasattr(record, 'research_tags') and record.research_tags:
            props["Research Tags"] = {
                "multi_select": [{"name": tag} for tag in record.research_tags[:10]]
            }

        if "quality_score" in fields and hasattr(record, 'quality_score') and record.quality_score is not None:
            props["Quality Score"] = {"number": record.quality_score}

        if "needs_review" in fields and hasattr(record, 'needs_review'):
            props["Needs Review"] = {"checkbox": bool(record.needs_review)}

        # Always add file_id as a hidden property for dedup
        props["file_id"] = {"rich_text": [{"text": {"content": record.file_id}}]}

        return props

    def _find_existing(self, file_id: str) -> str | None:
        """Search for an existing Notion page by file_id."""
        try:
            self._rate_limit()
            resp = requests.post(
                f"{self.API_BASE}/databases/{self.config.database_id}/query",
                headers=self._get_headers(),
                json={
                    "filter": {
                        "property": "file_id",
                        "rich_text": {"equals": file_id},
                    }
                },
                timeout=10,
            )
            if resp.status_code == 200:
                results = resp.json().get("results", [])
                if results:
                    return results[0]["id"]
            return None
        except Exception as e:
            logger.warning("Notion search failed: %s", e)
            return None

    def _create_page(self, properties: dict[str, Any], file_id: str) -> bool:
        """Create a new Notion page."""
        try:
            self._rate_limit()
            resp = requests.post(
                f"{self.API_BASE}/pages",
                headers=self._get_headers(),
                json={
                    "parent": {"database_id": self.config.database_id},
                    "properties": properties,
                },
                timeout=15,
            )
            if resp.status_code == 200:
                logger.info("Created Notion page for %s", file_id)
                return True
            logger.warning("Notion create failed: HTTP %d - %s", resp.status_code, resp.text[:200])
            return False
        except Exception as e:
            logger.error("Notion create error: %s", e)
            return False

    def _update_page(self, page_id: str, properties: dict[str, Any]) -> bool:
        """Update an existing Notion page."""
        try:
            self._rate_limit()
            resp = requests.patch(
                f"{self.API_BASE}/pages/{page_id}",
                headers=self._get_headers(),
                json={"properties": properties},
                timeout=15,
            )
            if resp.status_code == 200:
                logger.info("Updated Notion page %s", page_id)
                return True
            logger.warning("Notion update failed: HTTP %d - %s", resp.status_code, resp.text[:200])
            return False
        except Exception as e:
            logger.error("Notion update error: %s", e)
            return False
