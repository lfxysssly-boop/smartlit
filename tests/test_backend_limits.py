"""Tests for P1.2: File pre-check backend-specific thresholds."""
from __future__ import annotations

from smartlit.config import MinerUConfig


class TestBackendSpecificLimits:
    """Verify get_effective_limits returns correct values per backend."""

    def test_cloud_backend_uses_cloud_limits(self) -> None:
        """Cloud backend should use cloud_max_pages/cloud_max_file_size_mb."""
        config = MinerUConfig(
            backend="cloud_agent",
            max_pages=200,
            max_file_size_mb=200,
            cloud_max_pages=100,
            cloud_max_file_size_mb=50,
        )
        pages, size = config.get_effective_limits()
        assert pages == 100
        assert size == 50

    def test_local_backend_uses_local_limits(self) -> None:
        """Local backend should use local_max_pages/local_max_file_size_mb."""
        config = MinerUConfig(
            backend="local_cli",
            max_pages=200,
            max_file_size_mb=200,
            local_max_pages=500,
            local_max_file_size_mb=1000,
        )
        pages, size = config.get_effective_limits()
        assert pages == 500
        assert size == 1000

    def test_cloud_fallback_to_global(self) -> None:
        """Cloud backend should fall back to global limits when cloud-specific not set."""
        config = MinerUConfig(
            backend="cloud_agent",
            max_pages=200,
            max_file_size_mb=200,
        )
        pages, size = config.get_effective_limits()
        assert pages == 200
        assert size == 200

    def test_local_fallback_to_global(self) -> None:
        """Local backend should fall back to global limits when local-specific not set."""
        config = MinerUConfig(
            backend="local_cli",
            max_pages=200,
            max_file_size_mb=200,
        )
        pages, size = config.get_effective_limits()
        assert pages == 200
        assert size == 200

    def test_cloud_v4_backend(self) -> None:
        """cloud_v4 should also use cloud limits."""
        config = MinerUConfig(
            backend="cloud_v4",
            cloud_max_pages=150,
            cloud_max_file_size_mb=75,
        )
        pages, size = config.get_effective_limits()
        assert pages == 150
        assert size == 75

    def test_markitdown_backend_uses_local(self) -> None:
        """markitdown (non-cloud) should use local limits."""
        config = MinerUConfig(
            backend="markitdown",
            local_max_pages=300,
            local_max_file_size_mb=400,
        )
        pages, size = config.get_effective_limits()
        assert pages == 300
        assert size == 400

    def test_default_limits(self) -> None:
        """Default config should return 200/200."""
        config = MinerUConfig()
        pages, size = config.get_effective_limits()
        assert pages == 200
        assert size == 200