"""Tests for Phase 5 API endpoints."""
import pytest
from unittest.mock import patch, MagicMock

try:
    from fastapi.testclient import TestClient
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False

pytestmark = pytest.mark.skipif(not FASTAPI_AVAILABLE, reason="FastAPI not installed")


@pytest.fixture
def client(tmp_path):
    from smartlit.api import create_app
    from smartlit.config import SmartLitConfig

    config = SmartLitConfig()
    config.database.path = str(tmp_path / "test.db")
    config.api.auth_token = None
    app = create_app(config)
    return TestClient(app)


class TestSyncEndpoints:
    def test_sync_status(self, client):
        response = client.get("/sync/status")
        assert response.status_code == 200
        data = response.json()
        assert "notion" in data
        assert "webhook" in data

    def test_sync_test(self, client):
        response = client.post("/sync/test")
        assert response.status_code == 200

    def test_sync_record_not_found(self, client):
        response = client.post("/records/nonexistent/sync")
        assert response.status_code == 404


class TestSchedulerEndpoint:
    def test_scheduler_status(self, client):
        response = client.get("/scheduler/status")
        assert response.status_code == 200
        data = response.json()
        assert "enabled" in data
        assert "max_consecutive_errors" in data


class TestPipelineControllerEndpoints:
    def test_pipeline_status_no_controller(self, client):
        response = client.get("/pipeline/status")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["state"] in ("idle", "no_controller")

    def test_pipeline_pause_no_controller(self, client):
        response = client.post("/pipeline/pause")
        assert response.status_code == 200
        assert response.json()["status"] == "no_controller"

    def test_pipeline_resume_no_controller(self, client):
        response = client.post("/pipeline/resume")
        assert response.status_code == 200

    def test_pipeline_stop_no_controller(self, client):
        response = client.post("/pipeline/stop")
        assert response.status_code == 200

    def test_classify_not_found(self, client):
        response = client.post("/records/nonexistent/classify")
        assert response.status_code == 404
