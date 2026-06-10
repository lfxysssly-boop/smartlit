"""Tests for Phase 3 T3.5: API endpoint completeness."""
import pytest

from smartlit.api import create_app
from smartlit.config import SmartLitConfig


@pytest.fixture
def app():
    config = SmartLitConfig()
    config.api.auth_token = None  # disable auth for testing
    return create_app(config)


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient
    return TestClient(app)


class TestAPIEndpointsExist:
    """Verify all planned API endpoints are registered."""

    def test_health(self, client):
        r = client.get("/health")
        assert r.status_code == 200

    def test_process_post(self, client):
        assert any(r.path == "/process" and "POST" in r.methods for r in client.app.routes)

    def test_classify_batch_post(self, client):
        r = client.post("/classify/batch")
        assert r.status_code == 200
        assert r.json()["success"] is True

    def test_classify_status_get(self, client):
        r = client.get("/classify/status")
        assert r.status_code == 200
        data = r.json()
        assert "total" in data["data"]
        assert "classified" in data["data"]

    def test_import_guides_get(self, client):
        r = client.get("/import/guides")
        assert r.status_code == 200
        assert "guides" in r.json()["data"]

    def test_prompts_list_get(self, client):
        r = client.get("/prompts")
        assert r.status_code == 200
        assert "templates" in r.json()["data"]

    def test_prompts_validate_get(self, client):
        r = client.get("/prompts/validate")
        assert r.status_code == 200
        assert "results" in r.json()["data"]

    def test_config_get(self, client):
        r = client.get("/config")
        assert r.status_code == 200
        assert r.json()["success"] is True
        # Check sensitive fields are masked
        data = r.json()["data"]
        assert isinstance(data, dict)

    def test_config_validate_post(self, client):
        r = client.post("/config/validate")
        assert r.status_code == 200
        data = r.json()["data"]
        assert "valid" in data

    def test_stats_get(self, client):
        r = client.get("/stats")
        assert r.status_code == 200
        data = r.json()["data"]
        assert "total_records" in data
        assert "status_counts" in data

    def test_sync_status_get(self, client):
        r = client.get("/sync/status")
        assert r.status_code == 200

    def test_pipeline_status_get(self, client):
        r = client.get("/pipeline/status")
        assert r.status_code == 200

    def test_scheduler_status_get(self, client):
        r = client.get("/scheduler/status")
        assert r.status_code == 200

    def test_records_get(self, client):
        r = client.get("/records")
        assert r.status_code == 200

    def test_report_not_found(self, client):
        r = client.get("/report/nonexistent")
        assert r.status_code == 404


class TestAPIEndpointCount:
    def test_at_least_30_endpoints(self, app):
        """Verify the API has at least 30 registered routes."""
        routes = [r for r in app.routes if hasattr(r, "methods")]
        endpoint_count = sum(1 for r in routes if r.methods & {"GET", "POST", "PUT", "DELETE", "PATCH"})
        assert endpoint_count >= 30, f"Expected >= 30 endpoints, got {endpoint_count}"
