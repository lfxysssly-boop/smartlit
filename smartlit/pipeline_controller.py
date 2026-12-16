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
    PAUSING = "pausing"
    PAUSED = "paused"
    STOPPING = "stopping"


@dataclass
class PipelineStatus:
    state: PipelineState = PipelineState.STOPPED
    current_file: str | None = None
    progress: dict[str, Any] = field(default_factory=dict)


class PipelineController:
    """Controls pipeline execution with pause/resume/stop signals.

    A pause or stop request does not interrupt a file that has already started.
    The worker acquires each file boundary under the same lock as the controls.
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

    def pause(self) -> bool:
        """Ask the worker to pause before it starts another file."""
        with self._lock:
            if self._state in (PipelineState.PAUSING, PipelineState.PAUSED):
                return True
            if self._state != PipelineState.RUNNING:
                return False
            self._state = (
                PipelineState.PAUSING if self._current_file is not None
                else PipelineState.PAUSED
            )
            self._pause_event.clear()
            return True

    def resume(self) -> bool:
        """Continue the same job, including cancelling a pending pause."""
        with self._lock:
            if self._state not in (PipelineState.PAUSING, PipelineState.PAUSED):
                return False
            self._state = PipelineState.RUNNING
            self._pause_event.set()
            return True

    def stop(self, graceful: bool = True) -> bool:
        """End the job at a file boundary and wake a paused worker."""
        with self._lock:
            if self._state == PipelineState.STOPPING:
                return True
            if self._state == PipelineState.STOPPED:
                return False
            self._state = (
                PipelineState.STOPPING if self._current_file is not None
                else PipelineState.STOPPED
            )
            self._stop_event.set()
            self._pause_event.set()
            return True

    def begin_file(self, file_path: str) -> bool:
        """Wait at a safe boundary; claim a file only while running."""
        while True:
            with self._lock:
                if self._stop_event.is_set() or self._state == PipelineState.STOPPED:
                    return False
                if self._state == PipelineState.RUNNING:
                    self._current_file = file_path
                    return True
            self._pause_event.wait()

    def end_file(self) -> None:
        with self._lock:
            self._current_file = None
            if self._state == PipelineState.PAUSING:
                self._state = PipelineState.PAUSED

    def finish(self) -> None:
        """Clear active state without reporting that a normal run was stopped."""
        with self._lock:
            self._current_file = None
            self._state = PipelineState.STOPPED
            self._pause_event.set()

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
