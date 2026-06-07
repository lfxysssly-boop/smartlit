"""Tests for smartlit.scheduler (Phase 4 T4.1)."""
from __future__ import annotations

from unittest.mock import patch, MagicMock
import time

import pytest

from smartlit.scheduler import ScanScheduler
from smartlit.config import SchedulerConfig


class TestSchedulerConfig:
    """Test SchedulerConfig defaults."""

    def test_default_config(self):
        cfg = SchedulerConfig()
        assert cfg.enabled is False
        assert cfg.interval_minutes == 60
        assert cfg.scan_on_startup is False
        assert cfg.max_consecutive_errors == 5


class TestScanScheduler:
    """Test ScanScheduler functionality."""

    def test_init(self):
        scheduler = ScanScheduler()
        assert scheduler._running is False
        assert scheduler._paused is False
        assert scheduler._consecutive_errors == 0

    def test_status_default(self):
        scheduler = ScanScheduler()
        status = scheduler.status()
        assert status["running"] is False
        assert status["paused"] is False
        assert status["total_runs"] == 0
        assert status["last_run"] is None

    def test_stop_when_not_running(self):
        scheduler = ScanScheduler()
        assert scheduler.stop() is False

    def test_resume_when_not_paused(self):
        scheduler = ScanScheduler()
        assert scheduler.resume() is False

    def test_start_disabled(self):
        cfg = SchedulerConfig(enabled=False)
        scheduler = ScanScheduler(config=cfg)
        assert scheduler.start() is False

    def test_start_no_apscheduler(self):
        cfg = SchedulerConfig(enabled=True)
        scheduler = ScanScheduler(config=cfg)
        with patch("smartlit.scheduler._HAS_APSCHEDULER", False):
            assert scheduler.start() is False

    def test_execute_scan_success(self):
        mock_fn = MagicMock()
        scheduler = ScanScheduler(scan_fn=mock_fn)
        scheduler._execute_scan()
        assert scheduler._total_runs == 1
        assert scheduler._consecutive_errors == 0
        mock_fn.assert_called_once()

    def test_execute_scan_failure(self):
        mock_fn = MagicMock(side_effect=Exception("test error"))
        scheduler = ScanScheduler(scan_fn=mock_fn)
        scheduler._execute_scan()
        assert scheduler._total_runs == 1
        assert scheduler._consecutive_errors == 1
        assert scheduler._total_errors == 1

    def test_auto_pause_on_consecutive_errors(self):
        mock_fn = MagicMock(side_effect=Exception("persistent error"))
        cfg = SchedulerConfig(max_consecutive_errors=3)
        scheduler = ScanScheduler(config=cfg, scan_fn=mock_fn)
        for _ in range(3):
            scheduler._execute_scan()
        assert scheduler._paused is True
        assert scheduler._consecutive_errors == 3

    def test_execute_scan_skipped_when_paused(self):
        mock_fn = MagicMock()
        scheduler = ScanScheduler(scan_fn=mock_fn)
        scheduler._paused = True
        scheduler._execute_scan()
        mock_fn.assert_not_called()

    def test_resume_after_pause(self):
        mock_fn = MagicMock(side_effect=Exception("error"))
        cfg = SchedulerConfig(max_consecutive_errors=2)
        scheduler = ScanScheduler(config=cfg, scan_fn=mock_fn)
        scheduler._execute_scan()
        scheduler._execute_scan()
        assert scheduler._paused is True
        assert scheduler.resume() is True
        assert scheduler._paused is False
        assert scheduler._consecutive_errors == 0

    def test_error_resets_on_success(self):
        mock_fn = MagicMock()
        scheduler = ScanScheduler(scan_fn=mock_fn)
        scheduler._consecutive_errors = 3
        scheduler._execute_scan()
        assert scheduler._consecutive_errors == 0
        assert scheduler._last_error is None
