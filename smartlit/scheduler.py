"""Scheduled scanning for SmartLit (Phase 4 T4.1).

Uses APScheduler BackgroundScheduler for periodic directory scanning
with error counting and auto-pause on consecutive failures.
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Callable, Optional

from smartlit.config import SchedulerConfig
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.scheduler")

try:
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.interval import IntervalTrigger
    _HAS_APSCHEDULER = True
except ImportError:
    _HAS_APSCHEDULER = False


class ScanScheduler:
    """Periodic directory scanning using APScheduler.

    Features:
    - Configurable interval scanning
    - Error counter with auto-pause on consecutive failures
    - Start/stop/status control
    - Optional scan-on-startup
    """

    def __init__(
        self,
        config: SchedulerConfig | None = None,
        scan_fn: Callable[[], Any] | None = None,
    ) -> None:
        self.config = config or SchedulerConfig()
        self.scan_fn = scan_fn
        self._scheduler: Any = None
        self._running = False
        self._consecutive_errors = 0
        self._total_runs = 0
        self._total_errors = 0
        self._last_run: datetime | None = None
        self._last_error: str | None = None
        self._paused = False
        self._lock = threading.Lock()

    def start(self) -> bool:
        """Start the scheduler.

        Returns:
            True if started successfully, False otherwise
        """
        if not _HAS_APSCHEDULER:
            logger.error("APScheduler not installed. Install with: pip install apscheduler")
            return False

        if self._running:
            logger.warning("Scheduler is already running")
            return True

        if not self.config.enabled:
            logger.info("Scheduler is disabled in config")
            return False

        self._scheduler = BackgroundScheduler()
        self._scheduler.add_job(
            self._execute_scan,
            trigger=IntervalTrigger(minutes=self.config.interval_minutes),
            id="smartlit_scan",
            name="SmartLit periodic scan",
            replace_existing=True,
        )

        self._scheduler.start()
        self._running = True
        self._paused = False
        logger.info(
            "Scheduler started (interval=%d min)",
            self.config.interval_minutes,
        )

        # Scan on startup if configured
        if self.config.scan_on_startup:
            logger.info("Running initial scan (scan_on_startup=true)")
            self._execute_scan()

        return True

    def stop(self) -> bool:
        """Stop the scheduler.

        Returns:
            True if stopped, False if not running
        """
        if not self._running or self._scheduler is None:
            logger.warning("Scheduler is not running")
            return False

        self._scheduler.shutdown(wait=False)
        self._running = False
        self._paused = False
        logger.info("Scheduler stopped")
        return True

    def status(self) -> dict[str, Any]:
        """Return scheduler status."""
        return {
            "running": self._running,
            "paused": self._paused,
            "interval_minutes": self.config.interval_minutes,
            "total_runs": self._total_runs,
            "total_errors": self._total_errors,
            "consecutive_errors": self._consecutive_errors,
            "last_run": self._last_run.isoformat() if self._last_run else None,
            "last_error": self._last_error,
            "next_run": (
                self._scheduler.get_jobs()[0].next_run_time.isoformat()
                if self._running and self._scheduler and self._scheduler.get_jobs()
                else None
            ),
        }

    def resume(self) -> bool:
        """Resume a paused scheduler."""
        if not self._paused:
            return False
        self._paused = False
        self._consecutive_errors = 0
        logger.info("Scheduler resumed")
        return True

    def _execute_scan(self) -> None:
        """Execute a scan cycle with error tracking."""
        if self._paused:
            return

        with self._lock:
            self._total_runs += 1
            self._last_run = datetime.now()

            try:
                if self.scan_fn:
                    self.scan_fn()
                self._consecutive_errors = 0
                self._last_error = None
                logger.info("Scan cycle %d completed successfully", self._total_runs)
            except Exception as e:
                self._consecutive_errors += 1
                self._total_errors += 1
                self._last_error = str(e)
                logger.error(
                    "Scan cycle %d failed (%d consecutive errors): %s",
                    self._total_runs, self._consecutive_errors, e,
                )

                if self._consecutive_errors >= self.config.max_consecutive_errors:
                    self._paused = True
                    logger.warning(
                        "Scheduler auto-paused after %d consecutive errors",
                        self._consecutive_errors,
                    )
