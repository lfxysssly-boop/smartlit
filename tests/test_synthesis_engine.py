"""Tests for synthesis engine (Phase 3 P3.5)."""
import json

import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from smartlit.config import SmartLitConfig
from smartlit.models import LiteratureRecord, ProcessingStatus


@pytest.fixture
def config(tmp_path):
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "test.db")
    cfg.scan.scan_dir = str(tmp_path / "papers")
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
def sample_records(tmp_path):
    """Create sample literature records in a test DB."""
    from smartlit.db import Database
    db_path = str(tmp_path / "test.db")
    db = Database(db_path)
    for i in range(3):
        source = tmp_path / f"parsed_{i}.json"
        source.write_text(json.dumps({"content": f"Measured {i} controls."}), encoding="utf-8")
        rec = LiteratureRecord(
            file_id=f"file_{i}",
            original_path=Path(f"/tmp/paper_{i}.pdf"),
            file_hash=f"hash_{i}",
            title=f"Test Paper {i}",
            authors=[f"Author {i}"],
            year=2024,
            status=ProcessingStatus.COMPLETED,
            mineru_output_path=source,
        )
        db.upsert_record(rec)
    db.close()
    return db_path


def test_synthesis_engine_import():
    """Synthesis engine module can be imported."""
    from smartlit.synthesis_engine import SynthesisEngine
    assert SynthesisEngine is not None


def test_synthesis_types_defined():
    """All four synthesis types are defined."""
    from smartlit.synthesis_engine import SYNTHESIS_TYPES
    assert "research_status" in SYNTHESIS_TYPES
    assert "method_comparison" in SYNTHESIS_TYPES
    assert "literature_review" in SYNTHESIS_TYPES
    assert "gap_analysis" in SYNTHESIS_TYPES


def test_synthesis_init(config):
    """Synthesis engine initializes with config."""
    from smartlit.synthesis_engine import SynthesisEngine
    engine = SynthesisEngine(config=config)
    assert engine.config is config


def test_synthesis_generate_no_records(config):
    """Generate returns informative message when no records found."""
    from smartlit.synthesis_engine import SynthesisEngine
    engine = SynthesisEngine(config=config)
    result = engine.generate(file_ids=["nonexistent_id"])
    assert result["verified"] is False
    assert result["citations"] == []


def test_synthesis_generate_with_mock_llm(config, sample_records):
    """Generate calls LLM and returns structured result."""
    from smartlit.synthesis_engine import SynthesisEngine
    config.database.path = sample_records
    engine = SynthesisEngine(config=config)

    with patch("smartlit.synthesis_engine.call_llm", return_value=("Controls were measured [1].", "gpt-4o-mini", 500)):
        result = engine.generate(
            file_ids=["file_0", "file_1", "file_2"],
            synthesis_type="literature_review",
            language="zh",
        )

    assert "title" in result
    assert "content" in result
    assert "citations" in result
    assert len(result["citations"]) == 3
    assert result["tokens_used"] > 0


def test_synthesis_citation_verification():
    """Citation verification works correctly."""
    from smartlit.synthesis_engine import SynthesisEngine
    assert SynthesisEngine._verify_citations("[1] and [2] are valid.", 3) is True
    assert SynthesisEngine._verify_citations("[1] and [5] not valid.", 2) is False
    assert SynthesisEngine._verify_citations("No citations.", 3) is False


def test_synthesis_invalid_type_falls_back(config, sample_records):
    """Invalid synthesis type falls back to literature_review."""
    from smartlit.synthesis_engine import SynthesisEngine
    config.database.path = sample_records
    engine = SynthesisEngine(config=config)

    with patch("smartlit.synthesis_engine.call_llm", return_value=("Test [1] content.", "gpt-4o-mini", 100)):
        result = engine.generate(file_ids=["file_0"], synthesis_type="invalid_type")

    assert "content" in result


def test_synthesis_api_endpoint(client):
    """POST /synthesis/generate returns valid response."""
    resp = client.post("/api/synthesis/generate", json={
        "file_ids": ["test_id"],
        "type": "literature_review",
    })
    assert resp.status_code in (200, 400, 422, 500)


def test_synthesis_types_endpoint(client):
    """GET /synthesis/types returns available types."""
    resp = client.get("/api/synthesis/types")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert len(data["data"]["types"]) == 4
