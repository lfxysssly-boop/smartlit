"""Tests for Phase 3 API endpoints and frontend integration (P3.7-P3.8)."""
import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.config import SmartLitConfig
from smartlit.models import LiteratureRecord, ProcessingStatus


@pytest.fixture
def config(tmp_path):
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "test.db")
    cfg.scan.scan_dir = str(tmp_path / "papers")
    cfg.vector_store.path = str(tmp_path / "chroma")
    cfg.api.auth_token = None
    return cfg


@pytest.fixture
def pipeline(config):
    from smartlit.pipeline import Pipeline
    return Pipeline(config=config)


@pytest.fixture
def app(config, pipeline):
    from smartlit.api import create_app
    return create_app(config=config, pipeline=pipeline)


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient
    return TestClient(app)


class TestApiPrefixRoutes:
    """Test /api/ prefix route aliases."""

    def test_api_health(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_api_stats(self, client):
        r = client.get("/api/stats")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "total_records" in data["data"]

    def test_api_records(self, client):
        r = client.get("/api/records")
        assert r.status_code == 200
        data = r.json()
        assert "records" in data

    def test_api_config(self, client):
        r = client.get("/api/config")
        assert r.status_code == 200
        assert r.json()["success"] is True

    def test_api_pipeline_status(self, client):
        r = client.get("/api/pipeline/status")
        assert r.status_code == 200

    def test_api_synthesis_types(self, client):
        r = client.get("/api/synthesis/types")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert len(data["data"]["types"]) == 4

    def test_api_logs(self, client):
        r = client.get("/api/logs")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "logs" in data["data"]

    def test_api_import_guides(self, client):
        r = client.get("/api/import/guides")
        assert r.status_code == 200
        assert r.json()["success"] is True


class TestLogsEndpoint:
    """Test /logs endpoint."""

    def test_logs_default(self, client):
        r = client.get("/logs")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert isinstance(data["data"]["logs"], list)

    def test_logs_with_n(self, client):
        r = client.get("/logs?n=10")
        assert r.status_code == 200

    def test_logs_n_too_large(self, client):
        r = client.get("/logs?n=1000")
        assert r.status_code == 422


class TestSynthesisTypesEndpoint:
    """Test /synthesis/types endpoint."""

    def test_returns_all_types(self, client):
        r = client.get("/synthesis/types")
        assert r.status_code == 200
        types = r.json()["data"]["types"]
        type_ids = [t["id"] for t in types]
        assert "research_status" in type_ids
        assert "method_comparison" in type_ids
        assert "literature_review" in type_ids
        assert "gap_analysis" in type_ids

    def test_type_has_required_fields(self, client):
        r = client.get("/synthesis/types")
        for t in r.json()["data"]["types"]:
            assert "id" in t
            assert "label" in t
            assert "description" in t


class TestRAGEndpoint:
    """Test /rag/query endpoint."""

    def test_post_with_empty_question(self, client):
        r = client.post("/api/rag/query", json={"question": ""})
        assert r.status_code == 400

    def test_post_with_whitespace_question(self, client):
        r = client.post("/api/rag/query", json={"question": "   "})
        assert r.status_code == 400

    def test_get_returns_501(self, client):
        r = client.get("/rag/query")
        assert r.status_code == 501

    def test_post_with_mock_llm(self, client):
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = "Test [1] answer."
        mock_resp.usage = MagicMock()
        mock_resp.usage.total_tokens = 100
        with patch("smartlit.llm_utils.call_llm", return_value=mock_resp):
            r = client.post("/api/rag/query", json={"question": "test"})
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "answer" in data["data"]

    def test_post_scope_parameter(self, client):
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = "Answer."
        mock_resp.usage = MagicMock()
        mock_resp.usage.total_tokens = 50
        with patch("smartlit.llm_utils.call_llm", return_value=mock_resp):
            r = client.post("/api/rag/query", json={"question": "test", "scope": "recent"})
        assert r.status_code == 200


class TestSynthesisGenerateEndpoint:
    """Test /synthesis/generate endpoint."""

    def test_empty_file_ids(self, client):
        r = client.post("/api/synthesis/generate", json={"file_ids": []})
        assert r.status_code == 400

    def test_with_mock_llm(self, config, client):
        """Insert a record then test synthesis generation."""
        from smartlit.db import Database
        db = Database(config.database.path)
        db.upsert_record(LiteratureRecord(
            file_id="synth-001",
            original_path=Path("/test.pdf"),
            file_hash="hash-synth",
            title="Test Paper for Synthesis",
            authors=["Author A"],
            year=2024,
            status=ProcessingStatus.COMPLETED,
        ))
        db.close()

        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = "Introduction based on [1].\n\nBody content.\n\nConclusion from [1]."
        mock_resp.usage = MagicMock()
        mock_resp.usage.total_tokens = 200

        with patch("smartlit.llm_utils.call_llm", return_value=mock_resp):
            r = client.post("/api/synthesis/generate", json={
                "file_ids": ["synth-001"],
                "type": "literature_review",
            })
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "content" in data["data"]
        assert "citations" in data["data"]


class TestStaticFileServing:
    """Test SPA static file serving."""

    def test_serves_index_html(self, client):
        """Root path should serve index.html when web/dist exists."""
        from pathlib import Path
        if Path("web/dist").exists():
            r = client.get("/")
            assert r.status_code == 200
            assert "text/html" in r.headers.get("content-type", "")

    def test_spa_fallback(self, client):
        """Unknown paths should serve index.html for SPA routing."""
        from pathlib import Path
        if Path("web/dist").exists():
            r = client.get("/some/unknown/path")
            assert r.status_code == 200
            assert "text/html" in r.headers.get("content-type", "")


class TestEndpointCount:
    """Verify total endpoint count."""

    def test_at_least_30_endpoints(self, app):
        routes = [r for r in app.routes if hasattr(r, "methods")]
        endpoint_count = sum(1 for r in routes if r.methods & {"GET", "POST", "PUT", "DELETE", "PATCH"})
        assert endpoint_count >= 30, f"Expected >= 30 endpoints, got {endpoint_count}"
