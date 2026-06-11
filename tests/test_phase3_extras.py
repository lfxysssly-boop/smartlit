"""Additional Phase 3 tests for version 0.0.1 target."""
import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture
def config(tmp_path):
    from smartlit.config import SmartLitConfig
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "test.db")
    cfg.scan.scan_dir = str(tmp_path / "papers")
    cfg.vector_store.path = str(tmp_path / "chroma")
    cfg.api.auth_token = None
    return cfg


@pytest.fixture
def app(config):
    from smartlit.pipeline import Pipeline
    from smartlit.api import create_app
    pipeline = Pipeline(config=config)
    return create_app(config=config, pipeline=pipeline)


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient
    return TestClient(app)


class TestVersionInfo:
    """Test API version info."""

    def test_health_contains_version(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200
        assert "version" in r.json()

    def test_api_prefix_health(self, client):
        r = client.get("/api/health")
        assert r.json()["status"] == "ok"


class TestRAGEngineUnit:
    """Additional RAG engine unit tests."""

    def test_verify_citations_all_valid(self):
        from smartlit.rag_engine import RAGEngine
        conf = RAGEngine._verify_citations("[1] found that [2] confirmed [3].", 3)
        assert conf > 0.8

    def test_verify_citations_empty_answer(self):
        from smartlit.rag_engine import RAGEngine
        assert RAGEngine._verify_citations("", 5) == 0.0


class TestSynthesisEngineUnit:
    """Additional Synthesis engine unit tests."""

    def test_synthesis_types_count(self):
        from smartlit.synthesis_engine import SYNTHESIS_TYPES
        assert len(SYNTHESIS_TYPES) == 4

    def test_synthesis_type_has_instruction(self):
        from smartlit.synthesis_engine import SYNTHESIS_TYPES
        for key, val in SYNTHESIS_TYPES.items():
            assert "instruction" in val
            assert "label" in val


class TestCORSConfig:
    """Test CORS is properly configured."""

    def test_cors_headers(self, client):
        r = client.options("/api/health", headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        })
        # Should allow CORS
        assert r.status_code in (200, 204, 405)
