"""SmartLit v0.0.1 Phase 4 Integration Tests (P4.4).

Tests all 8 frontend tabs' API endpoints plus security headers and WebSocket routing.
Uses pytest fixtures with FastAPI TestClient for isolated, in-process testing.
"""
import pytest
from fastapi.testclient import TestClient

from smartlit.api import create_app
from smartlit.config import SmartLitConfig
from smartlit.pipeline import Pipeline


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def cfg(tmp_path):
    """Isolated SmartLitConfig pointing at a temp database."""
    c = SmartLitConfig()
    c.database.path = str(tmp_path / "test.db")
    c.api.auth_token = None  # disable auth for tests
    return c


@pytest.fixture()
def app(cfg):
    """FastAPI application wired to the test config."""
    return create_app(config=cfg)


@pytest.fixture()
def client(app):
    """Synchronous TestClient bound to the test app."""
    return TestClient(app)


# ===========================================================================
# Tab 0 – Literature Processing
# ===========================================================================

class TestTab0LiteratureProcessing:
    def test_process_endpoint_requires_body(self, client):
        """POST /process without body returns 422."""
        r = client.post("/api/process")
        assert r.status_code == 422

    def test_pipeline_status(self, client):
        """GET /pipeline/status returns state."""
        r = client.get("/api/pipeline/status")
        assert r.status_code == 200
        data = r.json()
        assert "state" in data.get("data", data)


# ===========================================================================
# Tab 1 – Literature Library
# ===========================================================================

class TestTab1LiteratureLibrary:
    def test_records_list(self, client):
        """GET /records returns records array."""
        r = client.get("/api/records")
        assert r.status_code == 200
        data = r.json()
        assert "records" in data

    def test_stats(self, client):
        """GET /stats returns stats."""
        r = client.get("/api/stats")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True


# ===========================================================================
# Tab 2 – Classification
# ===========================================================================

class TestTab2Classification:
    def test_classify_status(self, client):
        """GET /classify/status returns status."""
        r = client.get("/api/classify/status")
        assert r.status_code == 200

    def test_classify_batch_requires_auth_or_empty(self, client):
        """POST /classify/batch handles empty body."""
        r = client.post("/api/classify/batch")
        assert r.status_code in (200, 422)


# ===========================================================================
# Tab 3 – RAG Assistant
# ===========================================================================

class TestTab3RagAssistant:
    def test_rag_query_empty_question(self, client):
        """POST /rag/query with empty question returns 400."""
        r = client.post("/api/rag/query", json={"question": ""})
        assert r.status_code == 400

    def test_rag_query_whitespace(self, client):
        """POST /rag/query with whitespace returns 400."""
        r = client.post("/api/rag/query", json={"question": "   "})
        assert r.status_code == 400


# ===========================================================================
# Tab 4 – Synthesis Generator
# ===========================================================================

class TestTab4SynthesisGenerator:
    def test_synthesis_types(self, client):
        """GET /synthesis/types returns 4 types."""
        r = client.get("/api/synthesis/types")
        assert r.status_code == 200
        assert len(r.json()["data"]["types"]) == 4

    def test_synthesis_empty_ids(self, client):
        """POST /synthesis/generate with empty ids returns 400."""
        r = client.post("/api/synthesis/generate", json={"file_ids": []})
        assert r.status_code == 400


# ===========================================================================
# Tab 5 – Settings Panel
# ===========================================================================

class TestTab5SettingsPanel:
    def test_config_get(self, client):
        """GET /config returns configuration."""
        r = client.get("/api/config")
        assert r.status_code == 200
        assert r.json()["success"] is True

    def test_config_validate(self, client):
        """POST /config/validate validates config."""
        r = client.post("/api/config/validate", json={})
        assert r.status_code in (200, 422)


# ===========================================================================
# Tab 6 – Sync Manager
# ===========================================================================

class TestTab6SyncManager:
    def test_sync_status(self, client):
        """GET /sync/status returns status."""
        r = client.get("/api/sync/status")
        assert r.status_code == 200

    def test_sync_test(self, client):
        """POST /sync/test endpoint responds."""
        r = client.post("/api/sync/test")
        assert r.status_code in (200, 400, 500)


# ===========================================================================
# Tab 7 – System Diagnostics
# ===========================================================================

class TestTab7SystemDiagnostics:
    def test_health(self, client):
        """GET /health returns ok."""
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_index_status(self, client):
        """GET /index/status returns status."""
        r = client.get("/api/index/status")
        assert r.status_code == 200

    def test_scheduler_status(self, client):
        """GET /scheduler/status returns status."""
        r = client.get("/api/scheduler/status")
        assert r.status_code == 200


# ===========================================================================
# Security Headers
# ===========================================================================

class TestSecurityHeaders:
    def test_security_headers_present(self, client):
        """Responses include security headers."""
        r = client.get("/api/health")
        assert r.headers.get("X-Content-Type-Options") == "nosniff"
        assert r.headers.get("X-Frame-Options") == "DENY"
        assert r.headers.get("X-XSS-Protection") == "1; mode=block"


# ===========================================================================
# WebSocket Progress
# ===========================================================================

class TestWebSocketProgress:
    def test_websocket_endpoint_exists(self, client):
        """WebSocket /ws/progress endpoint is available."""
        # Just check the endpoint is registered
        routes = [r.path for r in client.app.routes if hasattr(r, "path")]
        assert "/ws/progress" in routes
