"""Tests for Task 29: Web API enhancement."""
import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.config import SmartLitConfig
from smartlit.models import LiteratureRecord, ProcessingStatus

# Skip all tests if FastAPI not available
pytest.importorskip("fastapi")
from fastapi.testclient import TestClient


@pytest.fixture
def config(tmp_path):
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "test.db")
    cfg.scan.scan_dir = str(tmp_path / "empty")
    cfg.obsidian.vault_path = str(tmp_path / "vault")
    return cfg


@pytest.fixture
def app(config):
    from smartlit.api import create_app
    from smartlit.pipeline import Pipeline

    pipeline = Pipeline(config=config)
    application = create_app(config=config, pipeline=pipeline, rate_limit=1000)
    return application


@pytest.fixture
def client(app):
    return TestClient(app)


class TestHealthEndpoint:
    """Test /health endpoint."""

    def test_health_returns_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "version" in data


class TestBatchProcessing:
    """Test POST /process/batch endpoint."""

    def test_batch_with_missing_files(self, client, tmp_path):
        """Batch with non-existent files should report not_found."""
        resp = client.post("/process/batch", json={
            "file_paths": [str(tmp_path / "nonexistent.pdf")],
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["submitted"] == 1
        assert data["results"][0]["status"] == "not_found"

    def test_batch_empty_list(self, client):
        """Empty batch should return empty results."""
        resp = client.post("/process/batch", json={"file_paths": []})
        assert resp.status_code == 200
        data = resp.json()
        assert data["submitted"] == 0


class TestExportEndpoint:
    """Test GET /export/{format} endpoint."""

    def test_export_bibtex(self, client, config):
        """Export BibTeX format."""
        # Insert a test record first
        from smartlit.db import Database
        db = Database(config.database.path)
        db.upsert_record(LiteratureRecord(
            file_id="export-001",
            original_path=Path("/test.pdf"),
            file_hash="hash-export",
            title="Test Paper",
            authors=["Author A"],
            year=2024,
            status=ProcessingStatus.COMPLETED,
        ))
        db.close()

        resp = client.get("/export/bibtex")
        assert resp.status_code == 200
        assert "Test Paper" in resp.text

    def test_export_json(self, client, config):
        from smartlit.db import Database
        db = Database(config.database.path)
        db.upsert_record(LiteratureRecord(
            file_id="export-002",
            original_path=Path("/test2.pdf"),
            file_hash="hash-export2",
            title="JSON Paper",
            status=ProcessingStatus.COMPLETED,
        ))
        db.close()

        resp = client.get("/export/json")
        assert resp.status_code == 200
        data = json.loads(resp.text)
        assert len(data) >= 1

    def test_export_invalid_format(self, client):
        resp = client.get("/export/xml")
        assert resp.status_code == 400

    def test_export_csv(self, client, config):
        from smartlit.db import Database
        db = Database(config.database.path)
        db.upsert_record(LiteratureRecord(
            file_id="export-003",
            original_path=Path("/test3.pdf"),
            file_hash="hash-export3",
            title="CSV Paper",
            status=ProcessingStatus.COMPLETED,
        ))
        db.close()

        resp = client.get("/export/csv")
        assert resp.status_code == 200
        assert "CSV Paper" in resp.text

    def test_export_ris(self, client, config):
        from smartlit.db import Database
        db = Database(config.database.path)
        db.upsert_record(LiteratureRecord(
            file_id="export-004",
            original_path=Path("/test4.pdf"),
            file_hash="hash-export4",
            title="RIS Paper",
            status=ProcessingStatus.COMPLETED,
        ))
        db.close()

        resp = client.get("/export/ris")
        assert resp.status_code == 200
        assert "RIS Paper" in resp.text


class TestRateLimiter:
    """Test rate limiting."""

    def test_rate_limit_allows_normal_traffic(self, config):
        from smartlit.api import create_app
        from smartlit.pipeline import Pipeline

        pipeline = Pipeline(config=config)
        app = create_app(config=config, pipeline=pipeline, rate_limit=5, rate_window=60)
        client = TestClient(app)

        for _ in range(5):
            resp = client.get("/health")
            assert resp.status_code == 200

    def test_rate_limit_blocks_excessive_traffic(self, tmp_path):
        from smartlit.api import create_app
        from smartlit.pipeline import Pipeline

        cfg = SmartLitConfig()
        cfg.database.path = str(tmp_path / "rl.db")
        cfg.scan.scan_dir = str(tmp_path / "empty")
        cfg.obsidian.vault_path = str(tmp_path / "vault")
        pipeline = Pipeline(config=cfg)
        app = create_app(config=cfg, pipeline=pipeline, rate_limit=3, rate_window=60)
        client = TestClient(app)

        for _ in range(3):
            resp = client.get("/health")
            assert resp.status_code == 200

        resp = client.get("/health")
        assert resp.status_code == 429


class TestRecordsEndpoint:
    """Test /records endpoint."""

    def test_records_pagination(self, client, config):
        from smartlit.db import Database
        db = Database(config.database.path)
        for i in range(5):
            db.upsert_record(LiteratureRecord(
                file_id=f"rec-{i:03d}",
                original_path=Path(f"/test{i}.pdf"),
                file_hash=f"hash-{i}",
                title=f"Paper {i}",
                status=ProcessingStatus.COMPLETED,
            ))
        db.close()

        resp = client.get("/records?page=1&page_size=2")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5
        assert len(data["records"]) == 2

    def test_records_filter_by_status(self, client, config):
        from smartlit.db import Database
        db = Database(config.database.path)
        db.upsert_record(LiteratureRecord(
            file_id="filter-001",
            original_path=Path("/f.pdf"),
            file_hash="hash-f",
            status=ProcessingStatus.FAILED,
        ))
        db.close()

        resp = client.get("/records?status=failed")
        assert resp.status_code == 200
        data = resp.json()
        assert all(r["status"] == "failed" for r in data["records"])
