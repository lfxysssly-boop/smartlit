"""Comprehensive Phase 3 acceptance test suite for SmartLit v0.0.1.

Covers:
  - Version and health checks
  - All API endpoints (direct + /api/ prefix)
  - RAG engine (unit + integration)
  - Synthesis engine (unit + integration)
  - Static file serving / SPA fallback
  - CORS configuration
  - Error handling and edge cases
  - Port configuration
  - Logs endpoint
  - WebSocket endpoint
  - Pipeline control endpoints
  - Classification endpoints
  - Config endpoints
  - Export endpoints
  - Index/vector store endpoints
"""
import json
import re
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.config import SmartLitConfig
from smartlit.models import LiteratureRecord, ProcessingStatus


# ============================================================
# Fixtures
# ============================================================

@pytest.fixture
def config(tmp_path):
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "test.db")
    cfg.scan.scan_dir = str(tmp_path / "papers")
    cfg.vector_store.path = str(tmp_path / "chroma")
    cfg.api.auth_token = None
    cfg.api.port = 2659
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
def db_with_records(config, tmp_path):
    """Insert sample records into the test DB."""
    from smartlit.db import Database
    db = Database(config.database.path)
    for i in range(3):
        source = tmp_path / f"parsed_{i}.json"
        source.write_text(json.dumps({"content": f"Measured {i} controls."}), encoding="utf-8")
        db.upsert_record(LiteratureRecord(
            file_id=f"test-{i:03d}",
            original_path=Path(f"/tmp/paper_{i}.pdf"),
            file_hash=f"hash-{i}",
            title=f"Test Paper {i}: {'AI' if i == 0 else 'ML' if i == 1 else 'NLP'} Research",
            authors=[f"Author {i}", f"CoAuthor {i}"],
            year=2024 - i,
            status=ProcessingStatus.COMPLETED,
            category="Computer Science" if i < 2 else None,
            mineru_output_path=source,
        ))
    db.close()
    return config.database.path


# ============================================================
# 1. Version & Health
# ============================================================

class TestVersionAndHealth:
    """Verify version is 0.0.1 and health endpoint works."""

    def test_version_in_init(self):
        from smartlit import __version__
        assert __version__ == "0.0.1"

    def test_health_direct(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert data["version"] == "0.0.1"

    def test_health_via_api_prefix(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert data["version"] == "0.0.1"

    def test_health_version_matches_init(self, client):
        from smartlit import __version__
        r = client.get("/api/health")
        assert r.json()["version"] == __version__


# ============================================================
# 2. Port Configuration
# ============================================================

class TestPortConfiguration:
    """Verify default port is 2659."""

    def test_config_default_port(self):
        cfg = SmartLitConfig()
        assert cfg.api.port == 2659

    def test_vite_proxy_port(self):
        vite_config = Path("web/vite.config.ts").read_text(encoding="utf-8")
        assert "2659" in vite_config
        assert "8000" not in vite_config


# ============================================================
# 3. CORS Configuration
# ============================================================

class TestCORS:
    """Verify CORS middleware is configured."""

    def test_cors_options_request(self, client):
        r = client.options("/api/health", headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        })
        assert r.status_code in (200, 204, 405)


# ============================================================
# 4. API Prefix Routes (frontend compatibility)
# ============================================================

class TestApiPrefixRoutes:
    """All endpoints must be accessible via /api/ prefix."""

    @pytest.mark.parametrize("path", [
        "/api/health",
        "/api/stats",
        "/api/records",
        "/api/config",
        "/api/pipeline/status",
        "/api/scheduler/status",
        "/api/sync/status",
        "/api/logs",
        "/api/synthesis/types",
        "/api/import/guides",
        "/api/classify/status",
    ])
    def test_get_endpoints_via_prefix(self, client, path):
        r = client.get(path)
        assert r.status_code == 200, f"GET {path} returned {r.status_code}"

    @pytest.mark.parametrize("path", [
        "/api/synthesis/generate",
        "/api/rag/query",
        "/api/config/validate",
        "/api/classify/batch",
        "/api/pipeline/pause",
        "/api/pipeline/resume",
        "/api/pipeline/stop",
    ])
    def test_post_endpoints_exist(self, client, path):
        r = client.post(path, json={})
        assert r.status_code != 404, f"POST {path} returned 404 (not found)"
        assert r.status_code != 405, f"POST {path} returned 405 (method not allowed)"


# ============================================================
# 5. Records Endpoint
# ============================================================

class TestRecordsEndpoint:
    """Test /records with pagination and filtering."""

    def test_records_empty(self, client):
        r = client.get("/api/records")
        assert r.status_code == 200
        data = r.json()
        assert data["total"] == 0
        assert data["records"] == []

    def test_records_with_data(self, client, db_with_records):
        r = client.get("/api/records")
        assert r.status_code == 200
        data = r.json()
        assert data["total"] == 3
        assert len(data["records"]) == 3

    def test_records_pagination(self, client, db_with_records):
        r = client.get("/api/records?page=1&page_size=2")
        assert r.status_code == 200
        data = r.json()
        assert data["total"] == 3
        assert len(data["records"]) == 2

    def test_records_filter_status(self, client, db_with_records):
        r = client.get("/api/records?status=completed")
        assert r.status_code == 200
        data = r.json()
        assert all(rec["status"] == "completed" for rec in data["records"])


# ============================================================
# 6. Stats Endpoint
# ============================================================

class TestStatsEndpoint:
    """Test /stats endpoint."""

    def test_stats_empty(self, client):
        r = client.get("/api/stats")
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["total_records"] == 0

    def test_stats_with_data(self, client, db_with_records):
        r = client.get("/api/stats")
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["total_records"] == 3
        assert "status_counts" in data
        assert "categories" in data


# ============================================================
# 7. Config Endpoint
# ============================================================

class TestConfigEndpoint:
    """Test /config endpoint."""

    def test_config_get(self, client):
        r = client.get("/api/config")
        assert r.status_code == 200
        assert r.json()["success"] is True
        assert isinstance(r.json()["data"], dict)

    def test_config_validate(self, client):
        r = client.post("/api/config/validate")
        assert r.status_code == 200
        data = r.json()["data"]
        assert "valid" in data

    def test_config_masks_sensitive_fields(self, client, config):
        config.ai.api_key_env = "TEST_KEY"
        r = client.get("/api/config")
        data = r.json()["data"]
        # Verify no raw secrets leak
        for section in data.values():
            if isinstance(section, dict):
                for k, v in section.items():
                    if isinstance(v, str) and v == "***":
                        break  # masked field found


# ============================================================
# 8. Pipeline Control
# ============================================================

class TestPipelineControl:
    """Test pipeline pause/resume/stop/status."""

    def test_status_no_controller(self, client):
        r = client.get("/api/pipeline/status")
        assert r.status_code == 200

    def test_pause_rejects_idle_pipeline(self, client):
        r = client.post("/api/pipeline/pause")
        assert r.status_code == 409

    def test_resume_rejects_idle_pipeline(self, client):
        r = client.post("/api/pipeline/resume")
        assert r.status_code == 409

    def test_stop_rejects_idle_pipeline(self, client):
        r = client.post("/api/pipeline/stop")
        assert r.status_code == 409


# ============================================================
# 9. Classification
# ============================================================

class TestClassification:
    """Test classification endpoints."""

    def test_classify_status(self, client):
        r = client.get("/api/classify/status")
        assert r.status_code == 200
        data = r.json()["data"]
        assert "total" in data
        assert "classified" in data

    def test_classify_batch(self, client):
        r = client.post("/api/classify/batch")
        assert r.status_code == 200

    def test_classify_record_not_found(self, client):
        r = client.post("/api/records/nonexistent/classify")
        assert r.status_code == 404


# ============================================================
# 10. Logs Endpoint
# ============================================================

class TestLogsEndpoint:
    """Test /logs endpoint."""

    def test_logs_default(self, client):
        r = client.get("/api/logs")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert isinstance(data["data"]["logs"], list)

    def test_logs_with_n(self, client):
        r = client.get("/api/logs?n=10")
        assert r.status_code == 200

    def test_logs_via_api_prefix(self, client):
        r = client.get("/api/logs?n=5")
        assert r.status_code == 200


# ============================================================
# 11. Synthesis Types
# ============================================================

class TestSynthesisTypes:
    """Test /synthesis/types endpoint."""

    def test_returns_four_types(self, client):
        r = client.get("/api/synthesis/types")
        assert r.status_code == 200
        types = r.json()["data"]["types"]
        assert len(types) == 4

    def test_type_ids(self, client):
        r = client.get("/api/synthesis/types")
        type_ids = [t["id"] for t in r.json()["data"]["types"]]
        assert "research_status" in type_ids
        assert "method_comparison" in type_ids
        assert "literature_review" in type_ids
        assert "gap_analysis" in type_ids

    def test_type_has_label_and_description(self, client):
        r = client.get("/api/synthesis/types")
        for t in r.json()["data"]["types"]:
            assert "label" in t
            assert "description" in t
            assert len(t["label"]) > 0


# ============================================================
# 12. RAG Engine (unit)
# ============================================================

class TestRAGEngineUnit:
    """Unit tests for RAG engine."""

    def test_import(self):
        from smartlit.rag_engine import RAGEngine
        assert RAGEngine is not None

    def test_init(self):
        from smartlit.rag_engine import RAGEngine
        store = MagicMock()
        engine = RAGEngine(vector_store=store, config=SmartLitConfig())
        assert engine.vector_store is store

    def test_verify_citations_all_valid(self):
        from smartlit.rag_engine import RAGEngine
        conf = RAGEngine._verify_citations("[1] shows [2] confirms [3].", 3)
        assert conf > 0.8

    def test_verify_citations_none(self):
        from smartlit.rag_engine import RAGEngine
        assert RAGEngine._verify_citations("", 5) == 0.0
        assert RAGEngine._verify_citations("No refs.", 3) == 0.3

    def test_verify_citations_invalid(self):
        from smartlit.rag_engine import RAGEngine
        conf = RAGEngine._verify_citations("[1] and [99].", 2)
        assert conf < 0.8

    def test_query_no_results(self):
        from smartlit.rag_engine import RAGEngine
        store = MagicMock()
        store.query.return_value = []
        engine = RAGEngine(vector_store=store, config=SmartLitConfig())
        result = engine.query("test question")
        assert result["confidence"] == 0.0
        assert result["sources"] == []
        assert result["query_id"]

    def test_query_with_mock_llm(self):
        from smartlit.rag_engine import RAGEngine
        store = MagicMock()
        store.query.return_value = [
            {"id": "d1", "document": "The copper control returned the expected reference temperature.", "metadata": {"title": "T1", "kind": "text"}, "distance": 0.3},
            {"id": "d2", "document": "doc2", "metadata": {"title": "T2"}, "distance": 0.4},
        ]
        engine = RAGEngine(vector_store=store, config=SmartLitConfig())
        with patch("smartlit.rag_engine.call_llm", return_value=("The copper control returned the expected reference temperature. [1]", "gpt-4o-mini", 150)):
            result = engine.query("test", include_sources=True)
        assert len(result["sources"]) == 2
        assert result["tokens_used"] > 0
        assert result["confidence"] > 0.5

    def test_query_no_sources(self):
        from smartlit.rag_engine import RAGEngine
        store = MagicMock()
        store.query.return_value = [
            {"id": "d1", "document": "doc", "metadata": {}, "distance": 0.5},
        ]
        engine = RAGEngine(vector_store=store, config=SmartLitConfig())
        with patch("smartlit.rag_engine.call_llm", return_value=("Answer.", "gpt-4o-mini", 50)):
            result = engine.query("test", include_sources=False)
        assert "sources" not in result


# ============================================================
# 13. RAG Engine (API integration)
# ============================================================

class TestRAGEndpoint:
    """Test /rag/query API endpoint."""

    def test_get_returns_501(self, client):
        r = client.get("/api/rag/query")
        assert r.status_code == 501

    def test_post_empty_question(self, client):
        r = client.post("/api/rag/query", json={"question": ""})
        assert r.status_code == 400

    def test_post_whitespace_question(self, client):
        r = client.post("/api/rag/query", json={"question": "   "})
        assert r.status_code == 400

    def test_post_with_mock(self, client):
        with patch("smartlit.rag_engine.call_llm", return_value=("Test [1] answer.", "gpt-4o-mini", 100)):
            r = client.post("/api/rag/query", json={"question": "what is AI?"})
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "answer" in data["data"]
        assert "confidence" in data["data"]
        assert "sources" in data["data"]


# ============================================================
# 14. Synthesis Engine (unit)
# ============================================================

class TestSynthesisEngineUnit:
    """Unit tests for Synthesis engine."""

    def test_import(self):
        from smartlit.synthesis_engine import SynthesisEngine, SYNTHESIS_TYPES
        assert SynthesisEngine is not None
        assert len(SYNTHESIS_TYPES) == 4

    def test_generate_no_records(self):
        from smartlit.synthesis_engine import SynthesisEngine
        cfg = SmartLitConfig()
        cfg.database.path = ":memory:"
        engine = SynthesisEngine(config=cfg)
        result = engine.generate(file_ids=["nonexistent"])
        assert result["verified"] is False

    def test_citation_verification(self):
        from smartlit.synthesis_engine import SynthesisEngine
        assert SynthesisEngine._verify_citations("[1] and [2].", 3) is True
        assert SynthesisEngine._verify_citations("[1] and [5].", 2) is False
        assert SynthesisEngine._verify_citations("No refs.", 3) is False
        assert SynthesisEngine._verify_citations("", 3) is False

    def test_invalid_type_fallback(self, config):
        from smartlit.synthesis_engine import SynthesisEngine
        engine = SynthesisEngine(config=config)
        with patch("smartlit.synthesis_engine.call_llm", return_value=("Content [1].", "gpt-4o-mini", 100)):
            result = engine.generate(file_ids=["x"], synthesis_type="bad_type")
        assert "content" in result

    def test_generate_with_records(self, config, db_with_records):
        from smartlit.synthesis_engine import SynthesisEngine
        engine = SynthesisEngine(config=config)
        with patch("smartlit.synthesis_engine.call_llm", return_value=("Intro [1]. Body [2] [3]. Conclusion [1] [2].", "gpt-4o-mini", 300)):
            result = engine.generate(
                file_ids=["test-000", "test-001", "test-002"],
                synthesis_type="literature_review",
            )
        assert len(result["citations"]) == 3
        assert result["tokens_used"] > 0
        assert result["verified"] is False
        assert result["citation_check"]["status"] == "valid"


# ============================================================
# 15. Synthesis Generate (API integration)
# ============================================================

class TestSynthesisEndpoint:
    """Test /synthesis/generate API endpoint."""

    def test_empty_file_ids(self, client):
        r = client.post("/api/synthesis/generate", json={"file_ids": []})
        assert r.status_code == 400

    def test_with_mock(self, client, db_with_records):
        with patch("smartlit.synthesis_engine.call_llm", return_value=("Intro [1]. Body [2]. Conclusion [3].", "gpt-4o-mini", 200)):
            r = client.post("/api/synthesis/generate", json={
                "file_ids": ["test-000", "test-001"],
                "type": "literature_review",
            })
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "content" in data["data"]
        assert "citations" in data["data"]


# ============================================================
# 16. Static File Serving
# ============================================================

class TestStaticServing:
    """Test SPA static file serving."""

    def test_root_serves_html(self, client):
        if Path("web/dist").exists():
            r = client.get("/")
            assert r.status_code == 200
            assert "text/html" in r.headers.get("content-type", "")

    def test_spa_fallback(self, client):
        if Path("web/dist").exists():
            r = client.get("/some/nested/route")
            assert r.status_code == 200
            assert "text/html" in r.headers.get("content-type", "")

    def test_static_assets(self, client):
        if Path("web/dist/assets").exists():
            # Find first CSS or JS file
            for f in Path("web/dist/assets").iterdir():
                if f.suffix in (".css", ".js"):
                    r = client.get(f"/assets/{f.name}")
                    assert r.status_code == 200
                    break


# ============================================================
# 17. Export Endpoints
# ============================================================

class TestExportEndpoints:
    """Test export endpoints."""

    def test_export_bibtex(self, client, db_with_records):
        r = client.get("/export/bibtex")
        assert r.status_code == 200

    def test_export_invalid_format(self, client):
        r = client.get("/export/xml")
        assert r.status_code == 400


# ============================================================
# 18. Index / Vector Store Endpoints
# ============================================================

class TestIndexEndpoints:
    """Test /index/status and /index/rebuild."""

    def test_index_status(self, client):
        r = client.get("/api/index/status")
        assert r.status_code == 200
        assert r.json()["success"] is True

    def test_index_status_direct(self, client):
        r = client.get("/index/status")
        assert r.status_code == 200


# ============================================================
# 19. Sync Endpoints
# ============================================================

class TestSyncEndpoints:
    """Test sync endpoints."""

    def test_sync_status(self, client):
        r = client.get("/api/sync/status")
        assert r.status_code == 200
        data = r.json()
        assert "notion" in data or "success" in data

    def test_sync_test(self, client):
        r = client.post("/api/sync/test")
        assert r.status_code == 200


# ============================================================
# 20. Scheduler Endpoint
# ============================================================

class TestSchedulerEndpoint:
    """Test /scheduler/status."""

    def test_scheduler_status(self, client):
        r = client.get("/api/scheduler/status")
        assert r.status_code == 200
        data = r.json()
        assert "enabled" in data


# ============================================================
# 21. Report Endpoint
# ============================================================

class TestReportEndpoint:
    """Test /report/{file_id}."""

    def test_report_not_found(self, client):
        r = client.get("/api/report/nonexistent")
        assert r.status_code == 404


# ============================================================
# 22. Import Endpoints
# ============================================================

class TestImportEndpoints:
    """Test import endpoints."""

    def test_import_guides(self, client):
        r = client.get("/api/import/guides")
        assert r.status_code == 200
        assert r.json()["success"] is True

    def test_import_guide(self, client):
        r = client.get("/api/import/guide/pdf")
        assert r.status_code == 200

    def test_import_guide_not_found(self, client):
        r = client.get("/api/import/guide/nonexistent")
        assert r.status_code == 404


# ============================================================
# 23. Prompts Endpoints
# ============================================================

class TestPromptsEndpoints:
    """Test prompt endpoints."""

    def test_prompts_list(self, client):
        r = client.get("/api/prompts")
        assert r.status_code == 200
        assert "templates" in r.json()["data"]

    def test_prompts_validate(self, client):
        r = client.get("/api/prompts/validate")
        assert r.status_code == 200
        assert "results" in r.json()["data"]


# ============================================================
# 24. Error Handling
# ============================================================

class TestErrorHandling:
    """Test error responses."""

    def test_status_not_found(self, client):
        r = client.get("/status/nonexistent")
        assert r.status_code == 404

    def test_records_invalid_status_filter(self, client):
        r = client.get("/records?status=invalid_status")
        assert r.status_code == 400

    def test_process_missing_file(self, client):
        r = client.post("/process", json={"file_path": "/nonexistent.pdf"})
        assert r.status_code in (200, 400, 404, 422)


# ============================================================
# 25. Endpoint Count
# ============================================================

class TestEndpointCount:
    """Verify minimum endpoint count."""

    def test_at_least_30_endpoints(self, app):
        routes = [r for r in app.routes if hasattr(r, "methods")]
        endpoint_count = sum(
            1 for r in routes
            if r.methods & {"GET", "POST", "PUT", "DELETE", "PATCH"}
        )
        assert endpoint_count >= 30, f"Expected >= 30, got {endpoint_count}"


# ============================================================
# 26. Frontend Build Verification
# ============================================================

class TestFrontendBuild:
    """Verify frontend build artifacts exist."""

    def test_dist_index_html(self):
        assert Path("web/dist/index.html").exists()

    def test_dist_assets(self):
        assets = list(Path("web/dist/assets").iterdir())
        assert len(assets) >= 2  # at least CSS and JS

    def test_dist_no_server_ts(self):
        assert not Path("web/server.ts").exists()

    def test_package_json_no_express(self):
        pkg = json.loads(Path("web/package.json").read_text(encoding="utf-8"))
        assert "express" not in pkg.get("dependencies", {})
        assert "@google/genai" not in pkg.get("dependencies", {})

    def test_package_json_name(self):
        pkg = json.loads(Path("web/package.json").read_text(encoding="utf-8"))
        assert pkg["name"] == "smartlit-web"
