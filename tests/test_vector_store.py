"""Tests for Phase 2 vector store and new index infrastructure."""
from pathlib import Path

import pytest

from smartlit.config import SmartLitConfig, load_config
from smartlit.vector_store import VectorStore


@pytest.fixture()
def config(tmp_path: Path) -> SmartLitConfig:
    config = SmartLitConfig()
    config.database.path = str(tmp_path / "test.db")
    config.vector_store.path = str(tmp_path / "chroma")
    config.vector_store.collection = "test_collection"
    return config


def test_vector_store_add_query_delete(tmp_path: Path):
    store = VectorStore(store_path=str(tmp_path / "chroma"), collection_name="unit")
    assert store.available is True

    added = store.add_documents(
        ids=["a", "b"],
        documents=["deep learning survey", "medical imaging review"],
        metadatas=[{"title": "A"}, {"title": "B"}],
    )
    assert added == 2
    assert store.count() == 2

    results = store.query("deep learning", top_k=2)
    assert len(results) >= 1
    assert results[0]["id"] in {"a", "b"}

    deleted = store.delete(["a"])
    assert deleted == 1
    assert store.count() == 1


def test_vector_store_status(config: SmartLitConfig):
    store = VectorStore(store_path=config.vector_store.path, collection_name=config.vector_store.collection)
    store.add_documents(ids=["x"], documents=["status test"], metadatas=[{"k": "v"}])
    status = store.status(enabled=config.vector_store.enabled)
    assert status.available is True
    assert status.enabled is True
    assert status.count == 1
    assert status.path == config.vector_store.path


def test_vector_store_rebuild_from_records(config: SmartLitConfig):
    store = VectorStore(store_path=config.vector_store.path, collection_name=config.vector_store.collection)

    class FakeRecord:
        def __init__(self):
            self.file_id = "fake-id"
            self.title = "AI Indexing"
            self.authors = ["Alice", "Bob"]
            self.year = 2026
            self.doi = "10.1234/example"
            self.category = "science"
            self.research_tags = ["ai", "indexing"]

    count = store.rebuild_from_records([FakeRecord()])
    assert count == 1
    results = store.query("AI Indexing Alice", top_k=1)
    assert results[0]["id"] == "fake-id"
    assert results[0]["metadata"]["category"] == "science"


def test_cli_index_commands(config: SmartLitConfig, tmp_path: Path):
    from typer.testing import CliRunner
    from smartlit.cli import app

    config_path = tmp_path / "config.yaml"
    config_path.write_text("vector_store:\n  enabled: true\n", encoding="utf-8")

    runner = CliRunner()
    result_status = runner.invoke(app, ["index", "status", "--config", str(config_path)])
    assert result_status.exit_code == 0
    assert "Vector Index Status" in result_status.output

    result_rebuild = runner.invoke(app, ["index", "rebuild", "--config", str(config_path)])
    assert result_rebuild.exit_code == 0
    assert "??????" in result_rebuild.output


def test_api_index_endpoints(config: SmartLitConfig):
    try:
        from fastapi.testclient import TestClient
    except ImportError:
        pytest.skip("FastAPI not installed")
    from smartlit.api import create_app

    app = create_app(config=config)
    client = TestClient(app)

    assert client.get("/index/status").status_code == 200
    assert client.get("/index/status").json()["success"] is True
    assert client.post("/index/rebuild").status_code == 200
    assert client.get("/rag/query").status_code == 501
    assert client.get("/rag/review/test-id").status_code == 501
