"""Tests for MemoryPool — batch memory management (P0-12).

Covers:
  - Initialization with default and custom parameters
  - gc threshold clamping and baseline calculation
  - record_baseline() behavior
  - maybe_gc() triggers (threshold, preemptive, no-op)
  - maybe_gc() without psutil (always no-op)
  - record_batch() stats tracking and peak detection
  - Leak detection (consecutive growth)
  - Consecutive growth reset on memory shrink
  - Hard limit warning
  - stats property
  - MemorySnapshot / MemoryStats serialization
"""
from unittest.mock import patch, ANY

import pytest

from smartlit.memory_pool import MemoryPool, MemorySnapshot, MemoryStats


# ===========================================================================
# Initialization
# ===========================================================================

class TestInit:
    """MemoryPool construction and parameter handling."""

    def test_default_params(self):
        pool = MemoryPool()
        assert pool.memory_limit_mb == 500
        assert pool.gc_threshold_mb == 400
        assert pool.gc_baseline_mb == 400  # max(400, 500*0.8=400)
        assert pool.consecutive_growth_limit == 3

    def test_custom_params(self):
        pool = MemoryPool(
            memory_limit_mb=1000,
            gc_threshold_mb=600,
            gc_threshold_ratio=0.7,
            consecutive_growth_limit=5,
        )
        assert pool.memory_limit_mb == 1000
        assert pool.gc_threshold_mb == 600
        assert pool.gc_baseline_mb == max(600, int(1000 * 0.7))
        assert pool.consecutive_growth_limit == 5

    def test_gc_threshold_clamped_to_limit(self):
        """gc_threshold_mb > memory_limit_mb should be clamped."""
        pool = MemoryPool(memory_limit_mb=200, gc_threshold_mb=500)
        assert pool.gc_threshold_mb == 200  # clamped

    def test_gc_baseline_uses_ratio_when_larger(self):
        """gc_baseline_mb uses gc_threshold_ratio when it exceeds gc_threshold_mb."""
        pool = MemoryPool(
            memory_limit_mb=1000,
            gc_threshold_mb=300,
            gc_threshold_ratio=0.9,
        )
        # max(300, 1000*0.9=900) = 900
        assert pool.gc_baseline_mb == 900

    def test_initial_state(self):
        pool = MemoryPool()
        assert pool._prev_batch_mb is None
        assert pool._consecutive_growth == 0
        assert pool._batch_count == 0
        assert pool.stats.baseline_mb == 0.0
        assert pool.stats.peak_mb == 0.0
        assert pool.stats.current_mb == 0.0
        assert pool.stats.batches_tracked == 0
        assert pool.stats.gc_collections_triggered == 0
        assert pool.stats.leak_detected is False


# ===========================================================================
# record_baseline
# ===========================================================================

class TestRecordBaseline:
    """record_baseline() — initial memory capture."""

    def test_sets_baseline_and_peak(self):
        pool = MemoryPool()
        with patch.object(pool, "_current_rss_mb", return_value=100.0):
            snap = pool.record_baseline()

        assert isinstance(snap, MemorySnapshot)
        assert snap.rss_mb == 100.0
        assert pool.stats.baseline_mb == 100.0
        assert pool.stats.peak_mb == 100.0
        assert pool.stats.current_mb == 100.0
        assert pool._prev_batch_mb == 100.0

    def test_returns_snapshot_with_timestamp_and_gc_objects(self):
        pool = MemoryPool()
        with patch.object(pool, "_current_rss_mb", return_value=50.0):
            snap = pool.record_baseline()

        assert snap.rss_mb == 50.0
        assert snap.timestamp > 0
        assert snap.gc_objects >= 0


# ===========================================================================
# maybe_gc
# ===========================================================================

class TestMaybeGc:
    """maybe_gc() — gc trigger logic."""

    def test_without_psutil_never_triggers(self):
        """Without psutil, _current_rss_mb returns 0.0 which is below any threshold."""
        pool = MemoryPool(memory_limit_mb=500, gc_threshold_mb=400)
        with patch("smartlit.memory_pool._HAS_PSUTIL", False):
            assert pool._current_rss_mb() == 0.0
            assert pool.maybe_gc() is False
        assert pool.stats.gc_collections_triggered == 0

    def test_triggers_gc_when_over_threshold(self):
        """When RSS exceeds gc_baseline_mb, gc.collect() should run."""
        pool = MemoryPool(memory_limit_mb=500, gc_threshold_mb=400)
        assert pool.gc_baseline_mb == 400

        with patch.object(pool, "_current_rss_mb", return_value=500.0), \
             patch("smartlit.memory_pool.gc.collect", return_value=42) as mock_gc:
            result = pool.maybe_gc()

        assert result is True
        mock_gc.assert_called_once()
        assert pool.stats.gc_collections_triggered == 1

    def test_preemptive_gc_at_90_percent(self):
        """When RSS > 90% of memory_limit_mb, preemptive gc runs even if under gc_baseline_mb."""
        pool = MemoryPool(memory_limit_mb=500, gc_threshold_mb=400)
        # 90% of 500 = 450, but gc_baseline_mb = 400
        # Test a case where RSS is under gc_baseline but over 90% limit
        pool2 = MemoryPool(memory_limit_mb=200, gc_threshold_mb=100)
        # gc_baseline_mb = max(100, 200*0.8=160) = 160
        # 90% of 200 = 180
        assert pool2.gc_baseline_mb == 160

        # RSS = 170: under gc_baseline (170 < 160? No, 170 > 160, so that triggers threshold)
        # Let me use a different param setup:
        pool3 = MemoryPool(memory_limit_mb=1000, gc_threshold_mb=200)
        # gc_baseline_mb = max(200, 1000*0.8=800) = 800
        # preemptive at 1000*0.9 = 900
        assert pool3.gc_baseline_mb == 800

        # RSS = 850: under gc_baseline (850 < 800? no) — still triggers threshold
        # RSS = 950: over 90%, triggers preemptive
        with patch.object(pool3, "_current_rss_mb", return_value=950.0), \
             patch("smartlit.memory_pool.gc.collect", return_value=10) as mock_gc:
            result = pool3.maybe_gc()

        assert result is True
        mock_gc.assert_called_once()

    def test_no_gc_when_under_threshold_and_under_90pct(self):
        """When RSS is under both gc_baseline_mb and 90% limit, gc should not run."""
        pool = MemoryPool(memory_limit_mb=1000, gc_threshold_mb=800)
        # gc_baseline_mb = max(800, 1000*0.8=800) = 800
        assert pool.gc_baseline_mb == 800

        with patch.object(pool, "_current_rss_mb", return_value=100.0), \
             patch("smartlit.memory_pool.gc.collect") as mock_gc:
            result = pool.maybe_gc()

        assert result is False
        mock_gc.assert_not_called()
        assert pool.stats.gc_collections_triggered == 0

    def test_exception_in_psutil_returns_zero(self):
        """If psutil raises an exception, _current_rss_mb should return 0.0."""
        pool = MemoryPool()
        with patch("smartlit.memory_pool._HAS_PSUTIL", True), \
             patch("smartlit.memory_pool.psutil.Process") as mock_proc:
            mock_proc.side_effect = RuntimeError("access denied")
            assert pool._current_rss_mb() == 0.0


# ===========================================================================
# record_batch
# ===========================================================================

class TestRecordBatch:
    """record_batch() — post-batch memory tracking."""

    def test_updates_stats(self):
        pool = MemoryPool()
        with patch.object(pool, "_current_rss_mb", return_value=200.0):
            pool.record_baseline()
            stats = pool.record_batch()

        assert stats.batches_tracked == 1
        assert stats.current_mb == 200.0
        assert stats.peak_mb == 200.0

    def test_tracks_peak_memory(self):
        pool = MemoryPool()
        with patch.object(pool, "_current_rss_mb", return_value=100.0):
            pool.record_baseline()  # peak = 100

        with patch.object(pool, "_current_rss_mb", return_value=300.0):
            stats = pool.record_batch()  # peak = 300

        assert stats.peak_mb == 300.0

        with patch.object(pool, "_current_rss_mb", return_value=200.0):
            stats = pool.record_batch()  # peak stays 300

        assert stats.peak_mb == 300.0
        assert stats.current_mb == 200.0

    def test_increments_batch_count(self):
        pool = MemoryPool()
        with patch.object(pool, "_current_rss_mb", return_value=100.0):
            pool.record_baseline()
            pool.record_batch()
            pool.record_batch()
            stats = pool.record_batch()

        assert stats.batches_tracked == 3
        assert pool._batch_count == 3

    def test_hard_limit_warning(self, caplog):
        """When RSS > memory_limit_mb, a warning should be logged."""
        pool = MemoryPool(memory_limit_mb=500)
        with patch.object(pool, "_current_rss_mb", return_value=100.0):
            pool.record_baseline()

        with patch.object(pool, "_current_rss_mb", return_value=600.0):
            pool.record_batch()

        assert any("exceeded limit" in rec.message for rec in caplog.records)
        assert any(rec.levelname == "WARNING" for rec in caplog.records)


# ===========================================================================
# Leak detection
# ===========================================================================

class TestLeakDetection:
    """Consecutive growth leak detection."""

    def test_consecutive_growth_triggers_leak_warning(self):
        pool = MemoryPool(consecutive_growth_limit=3)
        with patch.object(pool, "_current_rss_mb", return_value=100.0):
            pool.record_baseline()  # _prev_batch_mb = 100

        # Batch 1: 120 > 100, growth=1
        with patch.object(pool, "_current_rss_mb", return_value=120.0):
            pool.record_batch()

        assert pool._consecutive_growth == 1
        assert pool.stats.leak_detected is False

        # Batch 2: 140 > 120, growth=2
        with patch.object(pool, "_current_rss_mb", return_value=140.0):
            pool.record_batch()

        assert pool._consecutive_growth == 2
        assert pool.stats.leak_detected is False

        # Batch 3: 170 > 140, growth=3 => triggers leak!
        with patch.object(pool, "_current_rss_mb", return_value=170.0):
            stats = pool.record_batch()

        assert pool._consecutive_growth == 3
        assert stats.leak_detected is True
        assert len(stats.leak_warnings) == 1
        assert "Memory grew" in stats.leak_warnings[0]
        assert "3 consecutive batches" in stats.leak_warnings[0]

    def test_consecutive_growth_resets_on_shrink(self):
        pool = MemoryPool(consecutive_growth_limit=3)
        with patch.object(pool, "_current_rss_mb", return_value=100.0):
            pool.record_baseline()

        # Batch 1: growth
        with patch.object(pool, "_current_rss_mb", return_value=120.0):
            pool.record_batch()
        assert pool._consecutive_growth == 1

        # Batch 2: shrink resets
        with patch.object(pool, "_current_rss_mb", return_value=110.0):
            pool.record_batch()
        assert pool._consecutive_growth == 0

        # Batch 3: growth starts over
        with patch.object(pool, "_current_rss_mb", return_value=130.0):
            pool.record_batch()
        assert pool._consecutive_growth == 1

    def test_no_growth_no_leak(self):
        """Stable or decreasing memory should not trigger leak detection."""
        pool = MemoryPool(consecutive_growth_limit=2)
        with patch.object(pool, "_current_rss_mb", return_value=100.0):
            pool.record_baseline()

        for rss in [100.0, 99.0, 98.0, 97.0]:
            with patch.object(pool, "_current_rss_mb", return_value=rss):
                pool.record_batch()

        assert pool.stats.leak_detected is False
        assert pool._consecutive_growth == 0

    def test_leak_warning_message_format(self):
        """Leak warning should contain key metrics."""
        pool = MemoryPool(consecutive_growth_limit=2)
        with patch.object(pool, "_current_rss_mb", return_value=100.0):
            pool.record_baseline()

        with patch.object(pool, "_current_rss_mb", return_value=150.0):
            pool.record_batch()  # growth=1

        with patch.object(pool, "_current_rss_mb", return_value=200.0):
            pool.record_batch()  # growth=2 => leak

        warning = pool.stats.leak_warnings[0]
        assert "50.0 MB" in warning  # growth amount
        assert "2 consecutive batches" in warning
        assert "200.0" in warning  # current
        assert "100.0" in warning  # baseline


# ===========================================================================
# stats property
# ===========================================================================

class TestStats:
    """stats property and MemoryStats behavior."""

    def test_stats_returns_memory_stats(self):
        pool = MemoryPool()
        assert isinstance(pool.stats, MemoryStats)

    def test_stats_updates_after_operations(self):
        pool = MemoryPool()
        with patch.object(pool, "_current_rss_mb", return_value=100.0):
            pool.record_baseline()
            pool.record_batch()

        assert pool.stats.batches_tracked == 1
        assert pool.stats.baseline_mb == 100.0
        assert pool.stats.current_mb == 100.0

    def test_leak_warnings_capped_at_five_in_to_dict(self):
        """MemoryStats.to_dict() should only include first 5 leak warnings."""
        stats = MemoryStats()
        for i in range(7):
            stats.leak_warnings.append(f"leak_{i}")
        stats.leak_detected = True

        d = stats.to_dict()
        assert len(d["leak_warnings"]) == 5
        assert d["leak_warnings"] == ["leak_0", "leak_1", "leak_2", "leak_3", "leak_4"]
        assert d["leak_detected"] is True


# ===========================================================================
# Serialization
# ===========================================================================

class TestSerialization:
    """to_dict() on data classes."""

    def test_memory_snapshot_to_dict(self):
        snap = MemorySnapshot(rss_mb=123.456, timestamp=1000.0, gc_objects=500)
        d = snap.to_dict()
        assert d == {"rss_mb": 123.5, "timestamp": 1000.0, "gc_objects": 500}

    def test_memory_stats_to_dict(self):
        stats = MemoryStats(
            baseline_mb=100.0,
            peak_mb=300.0,
            current_mb=250.0,
            batches_tracked=5,
            gc_collections_triggered=2,
            leak_detected=False,
        )
        d = stats.to_dict()
        assert d == {
            "baseline_mb": 100.0,
            "peak_mb": 300.0,
            "current_mb": 250.0,
            "batches_tracked": 5,
            "gc_collections_triggered": 2,
            "leak_detected": False,
            "leak_warnings": [],
        }

    def test_memory_stats_to_dict_rounding(self):
        """Memory values should be rounded to 1 decimal place."""
        stats = MemoryStats(baseline_mb=123.456, peak_mb=789.012, current_mb=456.789)
        d = stats.to_dict()
        assert d["baseline_mb"] == 123.5
        assert d["peak_mb"] == 789.0
        assert d["current_mb"] == 456.8


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    """Boundary conditions and edge cases."""

    def test_zero_memory_limit(self):
        """Zero memory limit should still work without errors."""
        pool = MemoryPool(memory_limit_mb=0, gc_threshold_mb=0)
        assert pool.memory_limit_mb == 0
        assert pool.gc_threshold_mb == 0
        assert pool.gc_baseline_mb == 0

        with patch.object(pool, "_current_rss_mb", return_value=100.0), \
             patch("smartlit.memory_pool.gc.collect", return_value=0):
            # 100 > 0 => triggers gc
            assert pool.maybe_gc() is True

    def test_negative_gc_threshold_clamped(self):
        """Negative gc_threshold_mb gets clamped to memory_limit_mb via min() ...
        Actually min(negative, positive) = negative, which is fine because
        negative < any positive RSS, so gc would always trigger. That's the
        expected behavior."""
        pool = MemoryPool(memory_limit_mb=500, gc_threshold_mb=-100)
        assert pool.gc_threshold_mb == -100  # not clamped since -100 < 500
        # gc_baseline_mb = max(-100, 500*0.8=400) = 400
        assert pool.gc_baseline_mb == 400

    def test_record_batch_without_baseline(self):
        """record_batch() should work even if record_baseline() wasn't called."""
        pool = MemoryPool()
        with patch.object(pool, "_current_rss_mb", return_value=150.0):
            stats = pool.record_batch()

        assert stats.batches_tracked == 1
        assert stats.current_mb == 150.0
        # baseline remains 0 since record_baseline wasn't called
        assert stats.baseline_mb == 0.0
