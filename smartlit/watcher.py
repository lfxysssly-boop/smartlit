"""File watcher for SmartLit — monitors a directory for new documents."""
from __future__ import annotations

import fnmatch
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from smartlit.utils.logger import setup_logger

if TYPE_CHECKING:
    from smartlit.config import SmartLitConfig
    from smartlit.pipeline import Pipeline

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileCreatedEvent

    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False

logger = setup_logger("smartlit.watcher")


class _NewFileHandler(FileSystemEventHandler if WATCHDOG_AVAILABLE else object):
    """Handles file-creation events, applies filters, and debounces before processing."""

    def __init__(
        self,
        extensions: list[str],
        ignore_patterns: list[str],
        callback,
        debounce_seconds: float = 2.0,
    ) -> None:
        super().__init__()
        self.extensions = [ext.lower() for ext in extensions]
        self.ignore_patterns = ignore_patterns
        self._callback = callback
        self._debounce_seconds = debounce_seconds
        self._timers: dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # watchdog hook
    # ------------------------------------------------------------------
    def on_created(self, event):  # type: ignore[override]
        if event.is_directory:
            return
        path = Path(event.src_path)
        if not self._matches(path):
            return
        logger.info("New file detected (debouncing %.1fs): %s", self._debounce_seconds, path)
        self._schedule(path)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _matches(self, path: Path) -> bool:
        """Return True if the file passes extension and ignore filters."""
        if path.suffix.lower() not in self.extensions:
            return False
        for pattern in self.ignore_patterns:
            if fnmatch.fnmatch(path.name, pattern):
                return False
        return True

    def _schedule(self, path: Path) -> None:
        """Schedule (or reschedule) a debounced processing callback."""
        key = str(path)
        with self._lock:
            if key in self._timers:
                self._timers[key].cancel()
            timer = threading.Timer(self._debounce_seconds, self._fire, args=[path])
            timer.daemon = True
            timer.start()
            self._timers[key] = timer

    def _fire(self, path: Path) -> None:
        key = str(path)
        with self._lock:
            self._timers.pop(key, None)
        logger.info("Debounce complete, processing: %s", path)
        try:
            self._callback(path)
        except Exception:
            logger.exception("Error processing %s", path)

    def cancel_all(self) -> None:
        """Cancel all pending timers."""
        with self._lock:
            for timer in self._timers.values():
                timer.cancel()
            self._timers.clear()


class FileWatcher:
    """Monitors a directory for new document files and processes them via the Pipeline."""

    def __init__(self, config: SmartLitConfig, pipeline: Pipeline | None = None) -> None:
        if not WATCHDOG_AVAILABLE:
            raise ImportError(
                "watchdog is required for file watching. Install it with: pip install watchdog"
            )
        self._config = config
        self._pipeline = pipeline
        self._observer: Observer | None = None
        self._handler: _NewFileHandler | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def start(self) -> None:
        """Start watching the configured scan directory in a background thread."""
        scan_dir = Path(self._config.scan.scan_dir).expanduser().resolve()
        if not scan_dir.is_dir():
            logger.warning("Scan directory does not exist, creating: %s", scan_dir)
            scan_dir.mkdir(parents=True, exist_ok=True)

        self._handler = _NewFileHandler(
            extensions=self._config.scan.file_extensions,
            ignore_patterns=self._config.scan.ignore_patterns,
            callback=self._process_file,
            debounce_seconds=2.0,
        )
        self._observer = Observer()
        self._observer.schedule(self._handler, str(scan_dir), recursive=True)
        self._observer.daemon = True
        self._observer.start()
        logger.info("File watcher started on: %s", scan_dir)

    def stop(self) -> None:
        """Stop the watcher and cancel pending debounced events."""
        if self._handler is not None:
            self._handler.cancel_all()
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
        logger.info("File watcher stopped.")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _process_file(self, path: Path) -> None:
        """Process a single newly-detected file through the pipeline."""
        if self._pipeline is None:
            logger.warning("No pipeline configured; skipping processing of %s", path)
            return
        logger.info("Processing new file: %s", path)
        try:
            stats = self._pipeline.run()
            logger.info("Pipeline run completed for %s: %s", path, stats)
        except Exception:
            logger.exception("Pipeline failed for %s", path)
