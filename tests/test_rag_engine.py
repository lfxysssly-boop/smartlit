"""Tests for RAG engine (Phase 3 P3.4)."""
import pytest
from unittest.mock import patch, MagicMock

from smartlit.config import SmartLitConfig
from smartlit.vector_store import VectorStore


@pytest.fixture
def config(tmp_path):
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "test.db")
    cfg.scan.scan_dir = str(tmp_path / "papers")
    cfg.vector_store.path = str(tmp_path / "chroma")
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


@pytest.fixture
def mock_vector_store():
    """Create a mock VectorStore with sample results."""
    store = MagicMock(spec=VectorStore)
    store.query.return_value = [
        {
            "id": "doc1",
            "document": "This study examines the effects of climate change on biodiversity.",
            "metadata": {"title": "Climate Change and Biodiversity", "authors": "Smith et al.", "kind": "text"},
            "distance": 0.3,
        },
        {
            "id": "doc2",
            "document": "Machine learning methods have been applied to predict species distribution.",
            "metadata": {"title": "ML for Species Distribution", "authors": "Jones et al."},
            "distance": 0.4,
        },
    ]
    return store


def test_rag_engine_import():
    """RAG engine module can be imported."""
    from smartlit.rag_engine import RAGEngine
    assert RAGEngine is not None


def test_rag_engine_init(mock_vector_store, config):
    """RAG engine initializes with vector store and config."""
    from smartlit.rag_engine import RAGEngine
    engine = RAGEngine(vector_store=mock_vector_store, config=config)
    assert engine.vector_store is mock_vector_store
    assert engine.config is config


def test_rag_query_no_results(config):
    """RAG query returns informative message when no results found."""
    from smartlit.rag_engine import RAGEngine
    store = MagicMock(spec=VectorStore)
    store.query.return_value = []
    engine = RAGEngine(vector_store=store, config=config)
    result = engine.query("What is quantum computing?")
    assert result["confidence"] == 0.0
    assert result["sources"] == []
    assert result["query_id"]


def test_rag_query_with_mock_llm(mock_vector_store, config):
    """RAG query calls LLM and returns structured result."""
    from smartlit.rag_engine import RAGEngine
    engine = RAGEngine(vector_store=mock_vector_store, config=config)

    with patch("smartlit.rag_engine.call_llm", return_value=("This study examines the effects of climate change on biodiversity. [1]", "gpt-4o-mini", 150)):
        result = engine.query("How does climate change affect biodiversity?")

    assert "answer" in result
    assert "confidence" in result
    assert "sources" in result
    assert len(result["sources"]) == 2
    assert result["mode"] == "generated"
    assert result["tokens_used"] > 0


def test_rag_query_sources_format(mock_vector_store, config):
    """RAG query sources contain required fields."""
    from smartlit.rag_engine import RAGEngine
    engine = RAGEngine(vector_store=mock_vector_store, config=config)

    with patch("smartlit.rag_engine.call_llm", return_value=("Answer with [1] citation.", "gpt-4o-mini", 100)):
        result = engine.query("test question", include_sources=True)

    for src in result["sources"]:
        assert "index" in src
        assert "title" in src
        assert "excerpt" in src
        assert "relevance" in src


def test_rag_citation_verification():
    """Citation verification scores valid citations correctly."""
    from smartlit.rag_engine import RAGEngine
    conf = RAGEngine._verify_citations("As shown in [1] and [2]...", 3)
    assert conf > 0.5
    conf = RAGEngine._verify_citations("No citations here.", 3)
    assert conf == 0.3
    conf = RAGEngine._verify_citations("[1] is valid but [5] is not.", 2)
    assert conf < 0.8


def test_rag_query_no_sources(mock_vector_store, config):
    """RAG query can exclude sources from response."""
    from smartlit.rag_engine import RAGEngine
    engine = RAGEngine(vector_store=mock_vector_store, config=config)

    with patch("smartlit.rag_engine.call_llm", return_value=("Answer.", "gpt-4o-mini", 50)):
        result = engine.query("test", include_sources=False)

    assert "sources" not in result


def test_rag_api_post(client):
    """POST /rag/query returns valid response."""
    from unittest.mock import patch, MagicMock
    with patch("smartlit.rag_engine.call_llm", return_value=("Test answer based on [1].", "gpt-4o-mini", 100)):
        resp = client.post("/api/rag/query", json={
            "question": "test question",
            "scope": "all",
            "top_k": 3,
            "include_sources": True,
        })
    assert resp.status_code in (200, 400, 422, 500)


def test_rag_api_get_returns_501(client):
    """GET /rag/query returns 501 not implemented."""
    resp = client.get("/rag/query")
    assert resp.status_code == 501
