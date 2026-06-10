"""Multi-target sync for SmartLit (Phase 4 T4.4).

Coordinates synchronization to multiple knowledge bases:
Obsidian (native), Notion, and webhook notifications.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from smartlit.config import NotionSyncConfig, WebhookConfig, SmartLitConfig
from smartlit.models import LiteratureRecord
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.sync")


class SyncManager:
    """Coordinate sync across multiple targets.

    Manages Notion sync and webhook notifications, ensuring failures
    in one target don't block others or the main pipeline.
    """

    def __init__(self, config: SmartLitConfig) -> None:
        self.config = config
        self._notion_sync = None
        self._webhook_notifier = None

        # Lazy-init sync targets
        if config.notion_sync.enabled:
            from smartlit.sync.notion_sync import NotionSync
            self._notion_sync = NotionSync(config.notion_sync)

        if config.webhook.enabled:
            from smartlit.sync.webhook import WebhookNotifier
            self._webhook_notifier = WebhookNotifier(config.webhook)

        self._feishu_sync = None
        if config.feishu_sync.enabled:
            from smartlit.sync.feishu_sync import FeishuSync
            self._feishu_sync = FeishuSync(config.feishu_sync)

    @property
    def has_targets(self) -> bool:
        """Check if any sync target is configured."""
        return self._notion_sync is not None or self._webhook_notifier is not None or self._feishu_sync is not None

    def sync_record(
        self,
        record: LiteratureRecord,
        extracted_data: dict[str, Any] | None = None,
    ) -> dict[str, bool]:
        """Sync a record to all configured targets.

        Returns:
            Dict mapping target name to success status
        """
        results: dict[str, bool] = {}

        if self._notion_sync:
            try:
                results["notion"] = self._notion_sync.sync(record, extracted_data)
            except Exception as e:
                logger.error("Notion sync failed for %s: %s", record.file_id, e)
                results["notion"] = False

        if self._webhook_notifier:
            try:
                results["webhook"] = self._webhook_notifier.notify(
                    event="completed", record=record, extracted_data=extracted_data
                )
            except Exception as e:
                logger.error("Webhook notify failed for %s: %s", record.file_id, e)
                results["webhook"] = False

        if self._feishu_sync:
            try:
                results["feishu"] = self._feishu_sync.sync(record, extracted_data)
            except Exception as e:
                logger.error("Feishu sync failed for %s: %s", record.file_id, e)
                results["feishu"] = False

        return results

    def notify_failure(self, record: LiteratureRecord, error: str) -> dict[str, bool]:
        """Send failure notifications to configured targets."""
        results: dict[str, bool] = {}

        if self._webhook_notifier:
            try:
                results["webhook"] = self._webhook_notifier.notify(
                    event="failed", record=record, error=error
                )
            except Exception as e:
                logger.error("Webhook failure notify failed: %s", e)
                results["webhook"] = False

        return results

    def test_connections(self) -> dict[str, dict[str, Any]]:
        """Test connectivity to all configured targets."""
        results: dict[str, dict[str, Any]] = {}

        if self._notion_sync:
            results["notion"] = self._notion_sync.test_connection()

        if self._webhook_notifier:
            results["webhook"] = self._webhook_notifier.test_connection()

        if self._feishu_sync:
            results["feishu"] = self._feishu_sync.test_connection()

        return results

    def get_status(self) -> dict[str, Any]:
        """Get sync status for all targets."""
        status = {
            "notion": {
                "enabled": self.config.notion_sync.enabled,
                "connected": self._notion_sync is not None,
            },
            "webhook": {
                "enabled": self.config.webhook.enabled,
                "urls_count": len(self.config.webhook.urls),
            },
        }
        if self._feishu_sync:
            status["feishu"] = self._feishu_sync.get_status()
        else:
            status["feishu"] = {"enabled": self.config.feishu_sync.enabled}
        return status
