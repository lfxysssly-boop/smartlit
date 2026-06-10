"""Pipeline pause/resume/stop controller (Phase 5 T5.2)."""
import logging
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class PipelineState(str, Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"


@dataclass
class PipelineStatus:
    state: PipelineState = PipelineState.STOPPED
    current_file: str | None = None
    progress: dict[str, Any] = field(default_factory=dict)


class PipelineController:
    """Controls pipeline execution with pause/resume/stop signals.

    Uses threading.Event for thread-safe signal passing.
    State machine: STOPPED -> RUNNING -> PAUSED -> RUNNING -> STOPPED
    """

    def __init__(self) -> None:
        self._pause_event = threading.Event()
        self._stop_event = threading.Event()
        self._state = PipelineState.STOPPED
        self._current_file: str | None = None
        self._lock = threading.Lock()
        # Start with pause cleared (not paused)
        self._pause_event.set()

    @property
    def state(self) -> PipelineState:
        with self._lock:
            return self._state

    def start(self) -> None:
        """Transition to RUNNING state."""
        with self._lock:
            if self._state == PipelineState.STOPPED:
                self._state = PipelineState.RUNNING
                self._stop_event.clear()
                self._pause_event.set()  # Not paused
                logger.info("Pipeline started")

    def pause(self) -> None:
        """Pause the pipeline (current file finishes first)."""
        with self._lock:
            if self._state == PipelineState.RUNNING:
                self._state = PipelineState.PAUSED
                self._pause_event.clear()
                logger.info("Pipeline paused")

    def resume(self) -> None:
        """Resume from paused state."""
        with self._lock:
            if self._state == PipelineState.PAUSED:
                self._state = PipelineState.RUNNING
                self._pause_event.set()
                logger.info("Pipeline resumed")

    def stop(self, graceful: bool = True) -> None:
        """Stop the pipeline.

        Args:
            graceful: If True, wait for current file to complete.
                      If False, signal stop immediately.
        """
        with self._lock:
            if self._state in (PipelineState.RUNNING, PipelineState.PAUSED):
                self._state = PipelineState.STOPPED
                self._stop_event.set()
                self._pause_event.set()  # Unblock if paused
                logger.info("Pipeline stop requested (graceful=%s)", graceful)

    def set_current_file(self, file_path: str | None) -> None:
        """Update the currently processing file."""
        with self._lock:
            self._current_file = file_path

    def status(self) -> PipelineStatus:
        """Return current pipeline status."""
        with self._lock:
            return PipelineStatus(
                state=self._state,
                current_file=self._current_file,
                progress={},
            )

    def should_stop(self) -> bool:
        """Check if stop has been signaled. Call from worker threads."""
        return self._stop_event.is_set()

    def check_pause(self) -> None:
        """Block if paused. Call between stages/files in worker threads."""
        self._pause_event.wait()