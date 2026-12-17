"""Explicit synchronization of literature records to opted-in destinations."""
from __future__ import annotations

from typing import Any

from smartlit.config import SmartLitConfig
from smartlit.models import LiteratureRecord
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.sync")
_TARGETS = ("notion", "webhook", "feishu")


class SyncManager:
    """Coordinate configured adapters without ever sending automatically."""

    def __init__(self, config: SmartLitConfig) -> None:
        self.config = config
        self._notion_sync = None
        self._webhook_notifier = None
        self._feishu_sync = None
        if config.notion_sync.enabled:
            from smartlit.sync.notion_sync import NotionSync
            self._notion_sync = NotionSync(config.notion_sync)
        if config.webhook.enabled:
            from smartlit.sync.webhook import WebhookNotifier
            self._webhook_notifier = WebhookNotifier(config.webhook)
        if config.feishu_sync.enabled:
            from smartlit.sync.feishu_sync import FeishuSync
            self._feishu_sync = FeishuSync(config.feishu_sync)
        self._adapters = {
            "notion": self._notion_sync,
            "webhook": self._webhook_notifier,
            "feishu": self._feishu_sync,
        }

    @property
    def has_targets(self) -> bool:
        return any(self._adapters.values())

    def _selected(self, targets: list[str] | None) -> list[str]:
        if targets is None:
            return [key for key in _TARGETS if self._adapters[key] is not None]
        if any(target not in _TARGETS for target in targets):
            raise ValueError("Unknown synchronization target")
        return list(dict.fromkeys(targets))

    def sync_record(
        self, record: LiteratureRecord, extracted_data: dict[str, Any] | None = None,
        *, targets: list[str] | None = None,
    ) -> dict[str, bool]:
        """Send metadata to specified enabled targets; never send an original file."""
        results: dict[str, bool] = {}
        for key in self._selected(targets):
            adapter = self._adapters[key]
            results[key] = False
            if adapter is None or not adapter.configured:
                continue
            try:
                if key == "webhook":
                    if "completed" in self.config.webhook.events:
                        results[key] = adapter.notify("completed", record, extracted_data)
                else:
                    results[key] = adapter.sync(record, extracted_data)
            except Exception as exc:
                logger.error("%s sync did not confirm delivery (%s)", key, type(exc).__name__)
        return results

    def notify_failure(self, record: LiteratureRecord, error: str) -> dict[str, bool]:
        """Report a failure to a configured, opted-in webhook without local paths."""
        notifier = self._webhook_notifier
        if notifier is None:
            return {}
        if not notifier.configured or "failed" not in self.config.webhook.events:
            return {"webhook": False}
        try:
            # An error can contain paths, endpoints, or diagnostics. Send a generic event.
            return {"webhook": notifier.notify("failed", record, error="Processing failed")}
        except Exception as exc:
            logger.error("Webhook failure notification not delivered (%s)", type(exc).__name__)
            return {"webhook": False}

    def test_connections(
        self, targets: list[str] | None = None, *, send_webhook_ping: bool = False,
    ) -> dict[str, dict[str, Any]]:
        """Only an explicit ping request sends a webhook; other checks send no record."""
        results: dict[str, dict[str, Any]] = {}
        for key in self._selected(targets):
            adapter = self._adapters[key]
            if adapter is None:
                results[key] = {"ok": False, "scope": "configuration_only", "error": "Target is not enabled"}
            elif key == "webhook" and not send_webhook_ping:
                results[key] = {"ok": adapter.configured, "scope": "configuration_only",
                                "urls_count": len(self.config.webhook.urls)}
                if not adapter.configured:
                    results[key]["error"] = "Webhook has missing or invalid URLs"
            else:
                try:
                    results[key] = adapter.test_connection()
                except Exception as exc:
                    logger.error("%s connection test failed (%s)", key, type(exc).__name__)
                    results[key] = {"ok": False, "error": "Connection test failed"}
        return results

    def get_status(self) -> dict[str, dict[str, Any]]:
        """Return local configuration booleans and counts, not secrets or live claims."""
        result = {
            key: {"enabled": adapter is not None,
                  "configured": adapter is not None and adapter.configured}
            for key, adapter in self._adapters.items()
        }
        result["webhook"]["urls_count"] = len(self.config.webhook.urls)
        if self._webhook_notifier:
            result["webhook"].update(self._webhook_notifier.get_stats())
            result["webhook"]["events"] = list(self.config.webhook.events)
        if self._feishu_sync:
            result["feishu"].update(self._feishu_sync.get_status())
        return result
