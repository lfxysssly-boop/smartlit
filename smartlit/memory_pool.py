"""Memory pool management for SmartLit (P0-12).

Tracks memory usage across pipeline batches, auto-triggers garbage collection
at configurable thresholds, and detects potential memory leaks.

Design:
- Lightweight: zero-dependency baseline (psutil optional, used when available)
- Per-batch memory tracking: records memory delta before/after each batch
- Auto-gc: triggers gc.collect() when memory exceeds configurable threshold
- Leak detection: warns when memory grows consistently across batches
- 24h stability target: peak memory under 500MB for 100 papers
"""
from __future__ import annotations

import gc
import logging
import time
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

# Optional psutil for cross-platform memory measurement
try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False


@dataclass
class MemorySnapshot:
    """Memory usage at a point in time."""

    rss_mb: float  # Resident Set Size in MB
    timestamp: float
    gc_objects: int  # Number of tracked objects (gc.get_objects())

    def to_dict(self) -> dict[str, Any]:
        return {
            "rss_mb": round(self.rss_mb, 1),
            "timestamp": self.timestamp,
            "gc_objects": self.gc_objects,
        }


@dataclass
class MemoryStats:
    """Aggregate memory statistics across a pipeline run."""

    baseline_mb: float = 0.0
    peak_mb: float = 0.0
    current_mb: float = 0.0
    batches_tracked: int = 0
    gc_collections_triggered: int = 0
    leak_detected: bool = False
    leak_warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "baseline_mb": round(self.baseline_mb, 1),
            "peak_mb": round(self.peak_mb, 1),
            "current_mb": round(self.current_mb, 1),
            "batches_tracked": self.batches_tracked,
            "gc_collections_triggered": self.gc_collections_triggered,
            "leak_detected": self.leak_detected,
            "leak_warnings": self.leak_warnings[:5],
        }


class MemoryPool:
    """Memory manager for batch pipeline processing.

    Usage:
        pool = MemoryPool(memory_limit_mb=500, gc_threshold_mb=400)
        pool.record_baseline()

        for batch in batches:
            pool.maybe_gc()  # auto-trigger if threshold exceeded
            # ... process batch ...
            stats = pool.record_batch()
    """

    def __init__(
        self,
        memory_limit_mb: int = 500,
        gc_threshold_mb: int = 400,
        gc_threshold_ratio: float = 0.8,
        consecutive_growth_limit: int = 3,
    ) -> None:
        """
        Args:
            memory_limit_mb: Hard limit — warns if exceeded.
            gc_threshold_mb: Soft limit — triggers gc.collect() if RSS exceeds this.
            gc_threshold_ratio: Alternative threshold as fraction of memory_limit_mb.
            consecutive_growth_limit: Number of consecutive batch growths before leak warning.
        """
        self.memory_limit_mb = memory_limit_mb
        self.gc_threshold_mb = min(gc_threshold_mb, memory_limit_mb)
        self.gc_baseline_mb = max(gc_threshold_mb, int(memory_limit_mb * gc_threshold_ratio))
        self.consecutive_growth_limit = consecutive_growth_limit

        self._stats = MemoryStats()
        self._prev_batch_mb: float | None = None
        self._consecutive_growth = 0
        self._batch_count = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def record_baseline(self) -> MemorySnapshot:
        """Record initial memory usage as baseline."""
        snap = self._snapshot()
        self._stats.baseline_mb = snap.rss_mb
        self._stats.peak_mb = snap.rss_mb
        self._stats.current_mb = snap.rss_mb
        self._prev_batch_mb = snap.rss_mb
        logger.debug("Memory baseline: %.1f MB (%d gc objects)", snap.rss_mb, snap.gc_objects)
        return snap

    def maybe_gc(self) -> bool:
        """Run gc.collect() if memory exceeds threshold.

        Returns True if gc was triggered.
        """
        current = self._current_rss_mb()
        if current > self.gc_baseline_mb:
            collected = gc.collect()
            self._stats.gc_collections_triggered += 1
            freed_mb = current - self._current_rss_mb()
            logger.debug(
                "GC triggered: %.1f MB -> %.1f MB (freed ~%.0f MB, %d objects)",
                current, self._current_rss_mb(), max(0, freed_mb), collected,
            )
            return True

        # Also run gc if we're near the hard limit
        if current > self.memory_limit_mb * 0.9:
            gc.collect()
            self._stats.gc_collections_triggered += 1
            logger.info("Preemptive GC: %.1f MB near limit of %d MB", current, self.memory_limit_mb)
            return True

        return False

    def record_batch(self) -> MemoryStats:
        """Record memory after a batch and update stats.

        Call this after each batch completes.
        """
        snap = self._snapshot()
        self._batch_count += 1
        self._stats.batches_tracked = self._batch_count
        self._stats.current_mb = snap.rss_mb

        if snap.rss_mb > self._stats.peak_mb:
            self._stats.peak_mb = snap.rss_mb

        # Check for sustained growth (possible leak)
        if self._prev_batch_mb is not None and snap.rss_mb > self._prev_batch_mb:
            self._consecutive_growth += 1
            growth_mb = snap.rss_mb - self._prev_batch_mb
            if self._consecutive_growth >= self.consecutive_growth_limit:
                warning = (
                    "Memory grew %.1f MB over %d consecutive batches "
                    "(current=%.1f MB, baseline=%.1f MB, peak=%.1f MB)"
                    % (
                        growth_mb,
                        self._consecutive_growth,
                        snap.rss_mb,
                        self._stats.baseline_mb,
                        self._stats.peak_mb,
                    )
                )
                self._stats.leak_warnings.append(warning)
                self._stats.leak_detected = True
                logger.warning("Potential memory leak: %s", warning)
        else:
            self._consecutive_growth = 0

        self._prev_batch_mb = snap.rss_mb

        # Check hard limit
        if snap.rss_mb > self.memory_limit_mb:
            logger.warning(
                "Memory exceeded limit: %.1f MB > %d MB",
                snap.rss_mb, self.memory_limit_mb,
            )

        return self._stats

    @property
    def stats(self) -> MemoryStats:
        return self._stats

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    @staticmethod
    def _current_rss_mb() -> float:
        """Get current RSS in MB (cross-platform)."""
        if _HAS_PSUTIL:
            try:
                proc = psutil.Process()
                return proc.memory_info().rss / (1024 * 1024)
            except Exception:
                pass
        return 0.0

    def _snapshot(self) -> MemorySnapshot:
        """Take a memory snapshot."""
        return MemorySnapshot(
            rss_mb=self._current_rss_mb(),
            timestamp=time.time(),
            gc_objects=len(gc.get_objects()),
        )
