"""Explicit signed webhook delivery for SmartLit events."""
from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlsplit

import requests

from smartlit.config import WebhookConfig
from smartlit.models import LiteratureRecord
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.sync.webhook")


class WebhookNotifier:
    """Deliver events with the same UTF-8 and HMAC contract as a test ping."""

    def __init__(self, config: WebhookConfig) -> None:
        self.config = config
        self._send_count = 0
        self._fail_count = 0
        self._stats_lock = threading.Lock()

    @staticmethod
    def _valid_url(url: str) -> bool:
        try:
            parsed = urlsplit(url)
            return (
                parsed.scheme in {"http", "https"} and bool(parsed.hostname)
                and parsed.username is None and parsed.password is None
                and not parsed.fragment
                and (parsed.port is None or parsed.port > 0)
            )
        except (TypeError, ValueError):
            return False

    @property
    def configured(self) -> bool:
        return bool(self.config.urls) and all(self._valid_url(url) for url in self.config.urls)

    def _encode(self, payload: dict[str, Any]) -> tuple[bytes, dict[str, str]]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if self.config.secret:
            digest = hmac.new(self.config.secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
            headers["X-SmartLit-Signature"] = f"sha256={digest}"
        return body, headers

    def notify(
        self, event: str, record: LiteratureRecord | None = None,
        extracted_data: dict[str, Any] | None = None, error: str | None = None,
    ) -> bool:
        """Return true only if every configured receiver confirms delivery.

        A disabled/unsubscribed event is a no-op for direct callers. The
        SyncManager reports it as not delivered when specifically selected.
        """
        if not self.config.enabled or event not in self.config.events or not self.config.urls:
            return True
        if not self.configured:
            return False
        body, headers = self._encode(self._build_payload(event, record, extracted_data, error))
        # Bound concurrent receiver calls and wait for their actual outcomes.
        urls = tuple(self.config.urls)
        with ThreadPoolExecutor(max_workers=min(4, len(urls))) as pool:
            results = list(pool.map(lambda url: self._send(url, body, headers, attempts=3), urls))
        success_count = sum(result["ok"] for result in results)
        with self._stats_lock:
            self._send_count += success_count
            self._fail_count += len(urls) - success_count
        return success_count == len(urls)

    def test_connection(self) -> dict[str, Any]:
        """Explicitly send one signed metadata-free ping to each receiver."""
        if not self.config.enabled or not self.configured:
            return {"ok": False, "scope": "ping", "error": "Webhook has missing or invalid URLs"}
        body, headers = self._encode({"event": "ping", "source": "smartlit"})
        results = [
            {"index": index, **self._send(url, body, headers, attempts=1)}
            for index, url in enumerate(self.config.urls, 1)
        ]
        return {"ok": all(result["ok"] for result in results), "scope": "ping", "results": results}

    def get_stats(self) -> dict[str, int]:
        with self._stats_lock:
            return {"sent": self._send_count, "failed": self._fail_count}

    def _build_payload(
        self, event: str, record: LiteratureRecord | None,
        extracted_data: dict[str, Any] | None, error: str | None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "event": event, "source": "smartlit",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        if record is not None:
            payload["record"] = {
                "file_id": record.file_id, "title": record.title, "authors": record.authors,
                "year": record.year, "doi": record.doi, "category": record.category,
                "status": record.status.value,
            }
        if extracted_data:
            abstract = extracted_data.get("abstract_zh")
            payload["extracted"] = {
                "title": extracted_data.get("title"),
                "abstract": abstract[:500] if isinstance(abstract, str) else "",
                "relevance_score": extracted_data.get("relevance_score"),
            }
        if error:
            payload["error"] = "Processing failed"
        return payload

    @staticmethod
    def _send(url: str, body: bytes, headers: dict[str, str], *, attempts: int) -> dict[str, Any]:
        result: dict[str, Any] = {"ok": False, "error": "Webhook is unreachable"}
        for attempt in range(attempts):
            try:
                response = requests.post(
                    url, data=body, headers=headers, timeout=10, allow_redirects=False,
                )
                status = response.status_code
                result = {"ok": 200 <= status < 300, "status_code": status}
                if result["ok"] or (status not in (408, 429) and status < 500):
                    return result
            except Exception as exc:
                # Do not log URLs or raw requests exceptions: both may contain credentials.
                logger.warning("Webhook delivery attempt failed (%s)", type(exc).__name__)
                result = {"ok": False, "error": "Webhook is unreachable"}
            if attempt + 1 < attempts:
                time.sleep(2 ** attempt)
        return result
