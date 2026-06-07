"""Tests for the file watcher module."""
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

from smartlit.config import ScanConfig, SmartLitConfig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_config(tmp_path, extensions=None, ignore_patterns=None):
    """Build a minimal SmartLitConfig pointing at tmp_path."""
    cfg = SmartLitConfig()
    cfg.scan.scan_dir = str(tmp_path)
    cfg.scan.file_extensions = extensions or [".pdf", ".docx"]
    cfg.scan.ignore_patterns = ignore_patterns or ["*.tmp", ".*", "~*"]
    return cfg


# ---------------------------------------------------------------------------
# watcher module import guard
# ---------------------------------------------------------------------------
try:
    from smartlit.watcher import FileWatcher, _NewFileHandler, WATCHDOG_AVAILABLE
except ImportError:
    WATCHDOG_AVAILABLE = False


# Skip everything in this module if watchdog is not installed (runtime guard;
# in CI watchdog should always be present).
pytestmark = pytest.mark.skipif(not WATCHDOG_AVAILABLE, reason="watchdog not installed")


# ---------------------------------------------------------------------------
# _NewFileHandler unit tests
# ---------------------------------------------------------------------------

class TestNewFileHandler:

    def _make_handler(self, callback=None, extensions=None, ignore=None, debounce_seconds=0.1):
        return _NewFileHandler(
            extensions=extensions or [".pdf"],
            ignore_patterns=ignore or ["*.tmp", ".*"],
            callback=callback or MagicMock(),
            debounce_seconds=debounce_seconds,
        )

    def test_extension_filtering_accepts(self):
        handler = self._make_handler()
        assert handler._matches(Path("paper.pdf")) is True

    def test_extension_filtering_rejects(self):
        handler = self._make_handler()
        assert handler._matches(Path("image.png")) is False

    def test_ignore_pattern_rejects(self):
        handler = self._make_handler()
        assert handler._matches(Path(".hidden.pdf")) is False

    def test_ignore_tmp_pattern(self):
        handler = self._make_handler()
        assert handler._matches(Path("scratch.tmp")) is False

    def test_case_insensitive_extension(self):
        handler = self._make_handler(extensions=[".pdf"])
        assert handler._matches(Path("paper.PDF")) is True

    def test_debounce_delays_processing(self):
        """Processing should not happen until debounce period expires."""
        callback = MagicMock()
        handler = self._make_handler(callback=callback, extensions=[".pdf"])

        # Simulate a file-created event
        event = MagicMock()
        event.is_directory = False
        event.src_path = str(Path("/fake/paper.pdf"))

        handler.on_created(event)
        # Immediately — callback should NOT have been called yet
        callback.assert_not_called()

        # Wait for debounce to fire
        time.sleep(0.25)
        callback.assert_called_once()

    def test_debounce_coalesces_rapid_events(self):
        """Multiple rapid events for the same path should result in one callback."""
        callback = MagicMock()
        handler = self._make_handler(callback=callback, extensions=[".pdf"], debounce_seconds=0.15)

        event = MagicMock()
        event.is_directory = False
        event.src_path = str(Path("/fake/paper.pdf"))

        handler.on_created(event)
        time.sleep(0.05)
        handler.on_created(event)  # reschedule
        time.sleep(0.05)
        handler.on_created(event)  # reschedule again

        time.sleep(0.3)
        assert callback.call_count == 1

    def test_directory_events_ignored(self):
        callback = MagicMock()
        handler = self._make_handler(callback=callback)
        event = MagicMock()
        event.is_directory = True
        event.src_path = str(Path("/fake/subdir"))
        handler.on_created(event)
        time.sleep(0.2)
        callback.assert_not_called()

    def test_cancel_all_prevents_pending_callbacks(self):
        callback = MagicMock()
        handler = self._make_handler(callback=callback, debounce_seconds=0.5)
        event = MagicMock()
        event.is_directory = False
        event.src_path = str(Path("/fake/paper.pdf"))
        handler.on_created(event)
        handler.cancel_all()
        time.sleep(0.8)
        callback.assert_not_called()


# ---------------------------------------------------------------------------
# FileWatcher integration tests (mocked watchdog observer)
# ---------------------------------------------------------------------------

class TestFileWatcher:

    def test_start_creates_and_starts_observer(self, tmp_path):
        cfg = _make_config(tmp_path)
        watcher = FileWatcher(config=cfg)

        with patch("smartlit.watcher.Observer") as MockObserver:
            mock_obs_instance = MockObserver.return_value
            watcher.start()

            MockObserver.assert_called_once()
            mock_obs_instance.schedule.assert_called_once()
            mock_obs_instance.start.assert_called_once()
            assert watcher._observer is mock_obs_instance

            # Clean up
            watcher._observer = None  # prevent join on mock

    def test_stop_stops_observer(self, tmp_path):
        cfg = _make_config(tmp_path)
        watcher = FileWatcher(config=cfg)

        with patch("smartlit.watcher.Observer") as MockObserver:
            mock_obs_instance = MockObserver.return_value
            watcher.start()
            watcher.stop()

            mock_obs_instance.stop.assert_called_once()
            mock_obs_instance.join.assert_called_once()
            assert watcher._observer is None

    def test_process_file_calls_pipeline(self, tmp_path):
        cfg = _make_config(tmp_path)
        mock_pipeline = MagicMock()
        mock_pipeline.run.return_value = {"scanned": 1, "processed": 1}
        watcher = FileWatcher(config=cfg, pipeline=mock_pipeline)

        watcher._process_file(Path(tmp_path / "paper.pdf"))
        mock_pipeline.run.assert_called_once()

    def test_process_file_handles_pipeline_error(self, tmp_path):
        cfg = _make_config(tmp_path)
        mock_pipeline = MagicMock()
        mock_pipeline.run.side_effect = RuntimeError("boom")
        watcher = FileWatcher(config=cfg, pipeline=mock_pipeline)

        # Should not raise
        watcher._process_file(Path(tmp_path / "paper.pdf"))
        mock_pipeline.run.assert_called_once()

    def test_process_file_no_pipeline_logs_warning(self, tmp_path):
        cfg = _make_config(tmp_path)
        watcher = FileWatcher(config=cfg, pipeline=None)

        with patch("smartlit.watcher.logger") as mock_log:
            watcher._process_file(Path(tmp_path / "paper.pdf"))
            mock_log.warning.assert_called()

    def test_watchdog_not_installed_raises(self):
        """FileWatcher.__init__ should raise ImportError when watchdog is missing."""
        with patch("smartlit.watcher.WATCHDOG_AVAILABLE", False):
            with pytest.raises( ImportError, match="watchdog is required"):
                FileWatcher(config=SmartLitConfig())


# ---------------------------------------------------------------------------
# CLI watch command tests
# ---------------------------------------------------------------------------

class TestWatchCLI:

    def test_watch_command_starts_watcher(self, tmp_path):
        """The watch command should create a watcher, start it, and stop on interrupt."""
        from typer.testing import CliRunner
        from smartlit.cli import app

        cfg_path = tmp_path / "cfg.yaml"
        cfg_path.write_text("scan:\n  scan_dir: " + str(tmp_path).replace("\\", "/") + "\n")

        runner = CliRunner()

        with patch("smartlit.watcher.FileWatcher") as MockWatcher, \
             patch("smartlit.cli.Pipeline"), \
             patch("smartlit.cli.time.sleep", side_effect=KeyboardInterrupt):
            mock_watcher_instance = MockWatcher.return_value
            result = runner.invoke(app, ["watch", "--config", str(cfg_path)])

            assert result.exit_code == 0
            MockWatcher.assert_called_once()
            mock_watcher_instance.start.assert_called_once()
            mock_watcher_instance.stop.assert_called_once()

    def test_watch_command_shows_messages(self, tmp_path):
        """The watch command should print start and stop messages."""
        from typer.testing import CliRunner
        from smartlit.cli import app

        cfg_path = tmp_path / "cfg.yaml"
        cfg_path.write_text("scan:\n  scan_dir: " + str(tmp_path).replace("\\", "/") + "\n")

        runner = CliRunner()

        with patch("smartlit.watcher.FileWatcher") as MockWatcher, \
             patch("smartlit.cli.Pipeline"), \
             patch("smartlit.cli.time.sleep", side_effect=KeyboardInterrupt):
            result = runner.invoke(app, ["watch", "--config", str(cfg_path)])

            assert "文件监控已启动" in result.output or "监控" in result.output
            assert "文件监控已停止" in result.output or "停止" in result.output

    def test_existing_commands_still_work(self):
        """Sanity check: run/status/init commands are still registered."""
        from typer.testing import CliRunner
        from smartlit.cli import app

        runner = CliRunner()
        result = runner.invoke(app, ["--help"])
        assert "run" in result.output
        assert "status" in result.output
        assert "init" in result.output
        assert "watch" in result.output
