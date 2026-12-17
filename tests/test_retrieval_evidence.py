"""End-to-end checks over synthetic documents. Never download models in tests."""

import json

import pytest

from smartlit.config import SmartLitConfig
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.rag_engine import RAGEngine
from smartlit.vector_store import VectorStore


def record(tmp_path, name="paper", category="energy"):
    path = tmp_path / f"{name}.json"
    path.write_text(
        json.dumps(
            {
                "metadata": {"pages": 4},
                "source_pdf": "/not-public/secret.pdf",
                "page_texts": [
                    {"page": 1, "text": "Preface and acknowledgments."},
                    {"page": 3, "text": "城市屋顶光伏试验，发电量增长百分之十七。"},
                ],
            }
        ),
        encoding="utf-8",
    )
    return LiteratureRecord(
        file_id=name,
        original_path=tmp_path / f"{name}.pdf",
        title="Annual report",
        mineru_output_path=path,
        file_hash=name,
        category=category,
        status=ProcessingStatus.COMPLETED,
    )


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "smartlit.vector_store._model_cached", lambda: False, raising=False
    )
    config = SmartLitConfig()
    config.database.path = str(tmp_path / "library.db")
    config.vector_store.path = str(tmp_path / "index")
    return config


def test_api_evidence_is_scoped_and_no_generation_by_default(
    cfg, tmp_path, monkeypatch
):
    from fastapi.testclient import TestClient

    from smartlit.api import create_app
    from smartlit.db import Database

    def forbid(*args, **kwargs):
        pytest.fail("retrieval must not call an LLM")

    monkeypatch.setattr("smartlit.rag_engine.call_llm", forbid)
    db = Database(cfg.database.path)
    db.upsert_record(record(tmp_path))
    db.upsert_record(record(tmp_path, "other", "other-category"))
    db.close()
    with TestClient(create_app(config=cfg)) as client:
        assert client.post("/api/index/rebuild").json()["data"]["rebuilt"] == 4
        body = {"question": "屋顶光伏", "scope": "energy"}
        result = client.post("/api/rag/query", json=body).json()["data"]
        assert result["mode"] == "retrieval_only"
        assert result["retrieval_mode"] == "lexical"
        assert result["model"] == "none" and result["tokens_used"] == 0
        assert len(result["sources"]) == 1
        src = result["sources"][0]
        assert (src["file_id"], src["page"], src["pages"], src["kind"]) == (
            "paper",
            3,
            4,
            "page",
        )
        assert "百分之十七" in src["excerpt"]
        assert "not-public" not in json.dumps(result)
        assert (
            client.post("/api/rag/query", json={**body, "top_k": 0}).status_code == 422
        )
        result = client.post("/rag/query", json={"question": "远洋船舶"}).json()["data"]
        assert result["mode"] == "no_results" and not result["sources"]


def test_reindex_replaces_chunks_and_does_not_invent_pages(cfg, tmp_path):
    store = VectorStore(cfg.vector_store.path)
    rec = record(tmp_path)
    assert store.index_record(rec) == 2
    assert store.query("屋顶光伏")[0]["metadata"]["page"] == 3
    rec.mineru_output_path.write_text(json.dumps({"content": "air pollution"}))
    assert store.rebuild_from_records([rec]) == 1
    assert store.count() == 1 and not store.query("屋顶光伏")
    hit = store.query("air pollution")[0]
    assert hit["metadata"]["kind"] == "text" and not hit["metadata"].get("page")
    rec.mineru_output_path = None
    assert store.index_record(rec) == 1 and store.count() == 1
    hit = store.query("Annual report")[0]
    assert hit["metadata"]["kind"] == "metadata" and not hit["metadata"].get("page")


def test_failed_verification_never_counts_as_fact_checked(monkeypatch):
    monkeypatch.setattr(
        "smartlit.rag_engine.call_llm", lambda *a, **kw: ("error", "none", 0)
    )
    verification = RAGEngine(None)._verify_facts(
        "Unsupported claim [99].", "[1] Source"
    )
    assert verification["verified"] is False


def test_cached_minilm_body_paraphrase(tmp_path):
    """Uses the real embedding model. A missing cache must never trigger download."""
    from smartlit.vector_store import _model_cached

    if not _model_cached():
        pytest.skip("pre-cache Chroma all-MiniLM-L6-v2 to test real local embedding")
    rec = record(tmp_path)
    rec.mineru_output_path.write_text(
        json.dumps(
            {
                "metadata": {"pages": 3},
                "page_texts": [
                    {
                        "page": 1,
                        "text": "The astronomers observed planets orbiting a distant star.",
                    },
                    {
                        "page": 2,
                        "text": "The automobile was parked outside the garage.",
                    },
                    {
                        "page": 3,
                        "text": "The baker used fresh yeast for the sourdough loaf.",
                    },
                ],
            }
        )
    )
    store = VectorStore(str(tmp_path / "semantic"))
    assert store.rebuild_from_records([rec]) == 3
    result = RAGEngine(store).query("Where did they leave their car?", generate=False)
    assert result["retrieval_mode"] == "semantic"
    assert result["sources"][0]["page"] == 2
    assert "automobile" in result["sources"][0]["excerpt"]
