"""Tests for the FastAPI web API (Task 20)."""
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.config import SmartLitConfig
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.pipeline import Pipeline


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "test.db")
    cfg.scan.scan_dir = str(tmp_path / "papers")
    cfg.obsidian.vault_path = str(tmp_path / "vault")
    return cfg


@pytest.fixture
def pipeline(config):
    return Pipeline(config=config)


@pytest.fixture
def app(config, pipeline):
    from smartlit.api import create_app
    return create_app(config=config, pipeline=pipeline)


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient
    return TestClient(app)


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "version" in data


def test_list_records_empty(client):
    resp = client.get("/records")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert data["records"] == []


def test_list_records_with_data(client, pipeline):
    rec = LiteratureRecord(
        file_id="test-001",
        original_path=Path("/fake/test.pdf"),
        file_hash="abc123",
        title="Test Paper",
        authors=["Author A"],
        year=2024,
        status=ProcessingStatus.COMPLETED,
    )
    pipeline.db.upsert_record(rec)

    resp = client.get("/records")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["records"][0]["title"] == "Test Paper"


def test_list_records_pagination(client, pipeline):
    for i in range(25):
        rec = LiteratureRecord(
            file_id=f"pag-{i}",
            original_path=Path(f"/fake/{i}.pdf"),
            file_hash=f"hash-{i}",
            title=f"Paper {i}",
            status=ProcessingStatus.COMPLETED,
        )
        pipeline.db.upsert_record(rec)

    resp1 = client.get("/records?page=1&page_size=10")
    resp2 = client.get("/records?page=2&page_size=10")
    assert resp1.status_code == 200
    assert resp2.status_code == 200
    assert len(resp1.json()["records"]) == 10
    assert len(resp2.json()["records"]) == 10


def test_list_records_filter_status(app, pipeline):
    from fastapi.testclient import TestClient
    client = TestClient(app)
    for i, st in enumerate([ProcessingStatus.COMPLETED, ProcessingStatus.FAILED]):
        rec = LiteratureRecord(
            file_id=f"filter-{i}",
            original_path=Path(f"/fake/{i}.pdf"),
            file_hash=f"fhash-{i}",
            title=f"Paper {i}",
            status=st,
        )
        pipeline.db.upsert_record(rec)

    resp = client.get("/records?status=completed")
    assert resp.status_code == 200
    assert resp.json()["total"] == 1


def test_get_status_found(client, pipeline):
    rec = LiteratureRecord(
        file_id="status-001",
        original_path=Path("/fake/test.pdf"),
        file_hash="statushash",
        title="Status Paper",
        status=ProcessingStatus.EXTRACTING,
    )
    pipeline.db.upsert_record(rec)

    resp = client.get("/status/status-001")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "extracting"
    assert data["title"] == "Status Paper"


def test_get_status_not_found(client):
    resp = client.get("/status/nonexistent")
    assert resp.status_code == 404


def test_process_file_not_found(client, tmp_path):
    fake_path = tmp_path / "nonexistent.pdf"
    resp = client.post("/process", json={"file_path": str(fake_path)})
    assert resp.status_code in (404, 422)


def test_invalid_status_filter(client):
    resp = client.get("/records?status=invalid_status")
    assert resp.status_code == 400


def test_watch_stop_when_not_running(client):
    resp = client.post("/watch/stop")
    assert resp.status_code == 200
    assert resp.json()["status"] == "not_running"
