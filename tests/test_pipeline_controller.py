"""Tests for PipelineController (Phase 5 T5.2)."""
import threading
import time

import pytest

from smartlit.pipeline_controller import (
    PipelineController,
    PipelineState,
    PipelineStatus,
)


class TestInitialState:
    def test_initial_state_is_stopped(self):
        ctrl = PipelineController()
        assert ctrl.state == PipelineState.STOPPED

    def test_should_stop_false_initially(self):
        ctrl = PipelineController()
        assert ctrl.should_stop() is False

    def test_status_initial(self):
        ctrl = PipelineController()
        s = ctrl.status()
        assert s.state == PipelineState.STOPPED
        assert s.current_file is None
        assert s.progress == {}


class TestStart:
    def test_start_transitions_to_running(self):
        ctrl = PipelineController()
        ctrl.start()
        assert ctrl.state == PipelineState.RUNNING

    def test_start_only_from_stopped(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.start()  # no-op
        assert ctrl.state == PipelineState.RUNNING


class TestPause:
    def test_pause_transitions_to_paused(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.pause()
        assert ctrl.state == PipelineState.PAUSED

    def test_pause_only_from_running(self):
        ctrl = PipelineController()
        ctrl.pause()  # no-op, currently stopped
        assert ctrl.state == PipelineState.STOPPED

    def test_double_pause_idempotent(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.pause()
        ctrl.pause()  # no-op
        assert ctrl.state == PipelineState.PAUSED


class TestResume:
    def test_resume_transitions_to_running(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.pause()
        ctrl.resume()
        assert ctrl.state == PipelineState.RUNNING

    def test_resume_only_from_paused(self):
        ctrl = PipelineController()
        ctrl.resume()  # no-op, currently stopped
        assert ctrl.state == PipelineState.STOPPED

    def test_double_resume_idempotent(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.pause()
        ctrl.resume()
        ctrl.resume()  # no-op
        assert ctrl.state == PipelineState.RUNNING


class TestStop:
    def test_stop_from_running(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.stop()
        assert ctrl.state == PipelineState.STOPPED

    def test_stop_from_paused_unblocks(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.pause()
        # Verify pause_event is cleared (would block)
        assert not ctrl._pause_event.is_set()
        ctrl.stop()
        assert ctrl.state == PipelineState.STOPPED
        # stop() sets pause_event to unblock
        assert ctrl._pause_event.is_set()

    def test_stop_from_stopped_is_noop(self):
        ctrl = PipelineController()
        ctrl.stop()  # no-op
        assert ctrl.state == PipelineState.STOPPED

    def test_should_stop_true_after_stop(self):
        ctrl = PipelineController()
        ctrl.start()
        assert ctrl.should_stop() is False
        ctrl.stop()
        assert ctrl.should_stop() is True


class TestStateMachine:
    def test_full_cycle(self):
        ctrl = PipelineController()
        assert ctrl.state == PipelineState.STOPPED

        ctrl.start()
        assert ctrl.state == PipelineState.RUNNING

        ctrl.pause()
        assert ctrl.state == PipelineState.PAUSED

        ctrl.resume()
        assert ctrl.state == PipelineState.RUNNING

        ctrl.stop()
        assert ctrl.state == PipelineState.STOPPED

    def test_cycle_can_restart(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.stop()
        ctrl.start()
        assert ctrl.state == PipelineState.RUNNING


class TestCurrentFile:
    def test_set_current_file(self):
        ctrl = PipelineController()
        ctrl.set_current_file("/path/to/doc.pdf")
        s = ctrl.status()
        assert s.current_file == "/path/to/doc.pdf"

    def test_set_current_file_none(self):
        ctrl = PipelineController()
        ctrl.set_current_file("/path/to/doc.pdf")
        ctrl.set_current_file(None)
        assert ctrl.status().current_file is None

    def test_current_file_appears_in_status(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.set_current_file("paper.tex")
        s = ctrl.status()
        assert s.state == PipelineState.RUNNING
        assert s.current_file == "paper.tex"


class TestCheckPauseBlocking:
    def test_check_pause_blocks_when_paused(self):
        ctrl = PipelineController()
        ctrl.start()
        ctrl.pause()

        reached = threading.Event()

        def worker():
            ctrl.check_pause()
            reached.set()

        t = threading.Thread(target=worker)
        t.start()
        # Should still be blocked after a short wait
        assert not reached.wait(timeout=0.2)
        ctrl.resume()
        # Now should unblock
        assert reached.wait(timeout=2.0)
        t.join(timeout=2.0)

    def test_check_pause_passes_when_running(self):
        ctrl = PipelineController()
        ctrl.start()

        reached = threading.Event()

        def worker():
            ctrl.check_pause()
            reached.set()

        t = threading.Thread(target=worker)
        t.start()
        assert reached.wait(timeout=2.0)
        t.join(timeout=2.0)


class TestThreadSafety:
    def test_concurrent_pause_resume_stop(self):
        """Concurrent calls from multiple threads should not raise."""
        ctrl = PipelineController()
        ctrl.start()
        errors = []

        def hammer(actions):
            try:
                for action in actions:
                    action()
                    time.sleep(0.001)
            except Exception as e:
                errors.append(e)

        t1 = threading.Thread(target=hammer, args=([ctrl.pause, ctrl.resume] * 50,) )
        t2 = threading.Thread(target=hammer, args=([ctrl.resume, ctrl.stop, ctrl.start] * 50,) )
        t3 = threading.Thread(target=hammer, args=([ctrl.pause, ctrl.stop, ctrl.start] * 50,) )
        t1.start()
        t2.start()
        t3.start()
        t1.join(timeout=5)
        t2.join(timeout=5)
        t3.join(timeout=5)
        assert errors == [], f"Concurrent access raised: {errors}"
        # Should be in a valid state
        assert ctrl.state in PipelineState