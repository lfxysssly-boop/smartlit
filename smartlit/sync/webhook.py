"""Webhook notification for SmartLit (Phase 4 T4.4).

Sends JSON notifications to configured webhook URLs with HMAC signature
verification, retry logic, and async-like non-blocking behavior.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
from typing import Any, Optional

import requests

from smartlit.config import WebhookConfig
from smartlit.models import LiteratureRecord
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.sync.webhook")


class WebhookNotifier:
    """Send webhook notifications for pipeline events.

    Features:
    - HMAC-SHA256 signature verification
    - Async sending via background threads (non-blocking)
    - Retry with exponential backoff (3 attempts)
    - Configurable event filtering
    """

    def __init__(self, config: WebhookConfig) -> None:
        self.config = config
        self._send_count = 0
        self._fail_count = 0

    def notify(
        self,
        event: str,
        record: LiteratureRecord | None = None,
        extracted_data: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> bool:
        """Send webhook notification for an event.

        Args:
            event: Event type (e.g., "completed", "failed")
            record: Optional literature record
            extracted_data: Optional AI-extracted data
            error: Optional error message

        Returns:
            True if at least one webhook was sent successfully
        """
        if not self.config.enabled:
            return True

        if event not in self.config.events:
            return True  # Event not subscribed, skip silently

        if not self.config.urls:
            return True  # No URLs configured

        payload = self._build_payload(event, record, extracted_data, error)
        payload_json = json.dumps(payload, ensure_ascii=False)

        # Generate HMAC signature if secret is configured
        signature = None
        if self.config.secret:
            signature = hmac.new(
                self.config.secret.encode(),
                payload_json.encode(),
                hashlib.sha256,
            ).hexdigest()

        # Send to all URLs in background threads
        success_count = 0
        threads: list[threading.Thread] = []
        results: list[bool] = []

        for url in self.config.urls:
            result = [False]  # Mutable container for thread result

            def _send(u=url, r=result):
                r[0] = self._send_with_retry(u, payload_json, signature)

            t = threading.Thread(target=_send, daemon=True)
            threads.append(t)
            results.append(result)

        for t in threads:
            t.start()

        # Wait with timeout
        for t in threads:
            t.join(timeout=30)

        for r in results:
            if r[0]:
                success_count += 1

        self._send_count += success_count
        self._fail_count += len(self.config.urls) - success_count

        return success_count > 0

    def test_connection(self) -> dict[str, Any]:
        """Test webhook connectivity by sending a ping."""
        if not self.config.urls:
            return {"ok": False, "error": "No webhook URLs configured"}

        results = []
        for url in self.config.urls:
            try:
                payload = json.dumps({"event": "ping", "source": "smartlit"})
                headers = {"Content-Type": "application/json"}
                if self.config.secret:
                    sig = hmac.new(
                        self.config.secret.encode(),
                        payload.encode(),
                        hashlib.sha256,
                    ).hexdigest()
                    headers["X-SmartLit-Signature"] = sig

                resp = requests.post(url, data=payload, headers=headers, timeout=10)
                results.append({
                    "url": url,
                    "ok": resp.status_code < 400,
                    "status_code": resp.status_code,
                })
            except Exception as e:
                results.append({"url": url, "ok": False, "error": str(e)})

        all_ok = all(r["ok"] for r in results)
        return {"ok": all_ok, "results": results}

    def get_stats(self) -> dict[str, int]:
        return {"sent": self._send_count, "failed": self._fail_count}

    def _build_payload(
        self,
        event: str,
        record: LiteratureRecord | None,
        extracted_data: dict[str, Any] | None,
        error: str | None,
    ) -> dict[str, Any]:
        """Build webhook JSON payload."""
        payload: dict[str, Any] = {
            "event": event,
            "source": "smartlit",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

        if record:
            payload["record"] = {
                "file_id": record.file_id,
                "title": record.title,
                "authors": record.authors,
                "year": record.year,
                "doi": record.doi,
                "category": record.category,
                "status": record.status.value,
            }

        if extracted_data:
            payload["extracted"] = {
                "title": extracted_data.get("title"),
                "abstract": (extracted_data.get("abstract_zh") or "")[:500],
                "relevance_score": extracted_data.get("relevance_score"),
            }

        if error:
            payload["error"] = error

        return payload

    def _send_with_retry(
        self,
        url: str,
        payload: str,
        signature: str | None,
        max_retries: int = 3,
    ) -> bool:
        """Send webhook with exponential backoff retry."""
        headers = {"Content-Type": "application/json"}
        if signature:
            headers["X-SmartLit-Signature"] = f"sha256={signature}"

        for attempt in range(max_retries):
            try:
                resp = requests.post(
                    url, data=payload, headers=headers, timeout=10,
                )
                if resp.status_code < 400:
                    logger.debug("Webhook sent to %s (attempt %d)", url, attempt + 1)
                    return True
                logger.warning(
                    "Webhook to %s returned HTTP %d (attempt %d)",
                    url, resp.status_code, attempt + 1,
                )
            except Exception as e:
                logger.warning("Webhook to %s failed (attempt %d): %s", url, attempt + 1, e)

            if attempt < max_retries - 1:
                time.sleep(2 ** attempt)  # Exponential backoff: 1s, 2s

        logger.error("Webhook to %s failed after %d attempts", url, max_retries)
        return False
