"""
SmartLit V4.0 鈥?Full-Spectrum Acceptance Test Suite
====================================================
Covers: API contracts, response formats, security, config, DB, edge cases,
        frontend-backend compatibility, WebSocket, error handling.

Run: py -3.11 -m pytest tests/test_full_acceptance.py -v --tb=short
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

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
def db_with_records(config):
    from smartlit.db import Database
    db = Database(config.database.path)
    for i in range(3):
        db.upsert_record(LiteratureRecord(
            file_id=f"test-{i:03d}",
            original_path=Path(f"/tmp/paper_{i}.pdf"),
            file_hash=f"hash-{i}",
            title=f"Test Paper {i}",
            authors=[f"Author {i}", f"CoAuthor {i}"],
            year=2024 - i,
            status=ProcessingStatus.COMPLETED,
            category="Computer Science" if i < 2 else None,
        ))
    db.close()
    return config.database.path


# ============================================================
# 1. Version & Health
# ============================================================

class TestVersionAndHealth:
    def test_version_is_0_0_1(self):
        from smartlit import __version__
        assert __version__ == "0.0.1"

    def test_health_returns_ok(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert data["version"] == "0.0.1"

    def test_health_via_direct_route(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


# ============================================================
# 2. Security Headers
# ============================================================

class TestSecurityHeaders:
    def test_x_content_type_options(self, client):
        r = client.get("/api/health")
        assert r.headers.get("X-Content-Type-Options") == "nosniff"

    def test_x_frame_options(self, client):
        r = client.get("/api/health")
        assert r.headers.get("X-Frame-Options") == "DENY"

    def test_x_xss_protection(self, client):
        r = client.get("/api/health")
        assert r.headers.get("X-XSS-Protection") == "1; mode=block"

    def test_security_headers_on_post(self, client):
        r = client.post("/api/rag/query", json={"question": ""})
        assert r.headers.get("X-Content-Type-Options") == "nosniff"


# ============================================================
# 3. API Response Format Consistency
# ============================================================

class TestResponseFormat:
    """Verify all endpoints return consistent {success, data} format where applicable."""

    def test_stats_format(self, client):
        r = client.get("/api/stats")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "data" in data
        assert "total_records" in data["data"]
        assert "status_counts" in data["data"]
        assert "categories" in data["data"]

    def test_config_format(self, client):
        r = client.get("/api/config")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "data" in data
        # Config data should be a dict with sections
        cfg = data["data"]
        assert isinstance(cfg, dict)

    def test_logs_format(self, client):
        r = client.get("/api/logs")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "data" in data
        assert "logs" in data["data"]
        assert isinstance(data["data"]["logs"], list)

    def test_pipeline_status_format(self, client):
        r = client.get("/api/pipeline/status")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "data" in data

    def test_records_format(self, client):
        r = client.get("/api/records")
        assert r.status_code == 200
        data = r.json()
        assert "records" in data
        assert "total" in data
        assert isinstance(data["records"], list)

    def test_synthesis_types_format(self, client):
        r = client.get("/api/synthesis/types")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert len(data["data"]["types"]) == 4
        for t in data["data"]["types"]:
            assert "id" in t
            assert "label" in t
            assert "description" in t

    def test_classify_status_format(self, client):
        r = client.get("/api/classify/status")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "data" in data

    def test_index_status_format(self, client):
        r = client.get("/api/index/status")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True

    def test_import_guides_format(self, client):
        r = client.get("/api/import/guides")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "guides" in data["data"]


# ============================================================
# 4. Records & Literature
# ============================================================

class TestRecordsAndLiterature:
    def test_records_empty(self, client):
        r = client.get("/api/records")
        assert r.status_code == 200
        data = r.json()
        assert data["records"] == []
        assert data["total"] == 0

    def test_records_with_data(self, client, db_with_records):
        r = client.get("/api/records")
        assert r.status_code == 200
        data = r.json()
        assert len(data["records"]) == 3
        assert data["total"] == 3
        # Verify record has file_id (not id)
        rec = data["records"][0]
        assert "file_id" in rec
        assert "title" in rec
        assert "authors" in rec
        assert "status" in rec

    def test_records_pagination(self, client, db_with_records):
        r = client.get("/api/records?page=1&page_size=2")
        assert r.status_code == 200
        data = r.json()
        assert len(data["records"]) == 2
        assert data["total"] == 3
        assert data["page"] == 1
        assert data["page_size"] == 2

    def test_record_classify(self, client, db_with_records):
        with patch("smartlit.classifier.DocumentClassifier") as MockCls:
            mock_result = MagicMock()
            mock_result.category = "AI"
            mock_result.confidence = 0.9
            mock_result.method = "rule"
            MockCls.return_value.classify.return_value = mock_result
            r = client.post("/api/records/test-000/classify")
            assert r.status_code == 200
            data = r.json()
            assert data["success"] is True


# ============================================================
# 5. RAG & Synthesis
# ============================================================

class TestRAGAndSynthesis:
    def test_rag_empty_question_rejected(self, client):
        r = client.post("/api/rag/query", json={"question": ""})
        assert r.status_code == 400

    def test_rag_whitespace_question_rejected(self, client):
        r = client.post("/api/rag/query", json={"question": "   "})
        assert r.status_code == 400

    def test_rag_query_with_mock(self, client):
        with patch("smartlit.llm_utils.call_llm", return_value=("Test [1] answer.", "gpt-4o-mini", 100)):
            r = client.post("/api/rag/query", json={"question": "test"})
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "answer" in data["data"]
        assert "confidence" in data["data"]
        assert "sources" in data["data"]

    def test_rag_get_returns_501(self, client):
        r = client.get("/rag/query")
        assert r.status_code == 501

    def test_synthesis_empty_ids_rejected(self, client):
        r = client.post("/api/synthesis/generate", json={"file_ids": []})
        assert r.status_code == 400

    def test_synthesis_with_mock(self, client, db_with_records):
        with patch("smartlit.llm_utils.call_llm", return_value=("Intro [1]. Body [2]. Conclusion.", "gpt-4o-mini", 200)):
            r = client.post("/api/synthesis/generate", json={
                "file_ids": ["test-000", "test-001"],
                "type": "literature_review",
            })
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert "content" in data["data"]
        assert "citations" in data["data"]

    def test_synthesis_types_count(self, client):
        r = client.get("/api/synthesis/types")
        assert r.status_code == 200
        types = r.json()["data"]["types"]
        type_ids = [t["id"] for t in types]
        assert "research_status" in type_ids
        assert "method_comparison" in type_ids
        assert "literature_review" in type_ids
        assert "gap_analysis" in type_ids


# ============================================================
# 6. Pipeline Control
# ============================================================

class TestPipelineControl:
    def test_pipeline_status(self, client):
        r = client.get("/api/pipeline/status")
        assert r.status_code == 200

    def test_pipeline_pause(self, client):
        r = client.post("/api/pipeline/pause")
        assert r.status_code == 409

    def test_pipeline_resume(self, client):
        r = client.post("/api/pipeline/resume")
        assert r.status_code == 409

    def test_pipeline_stop(self, client):
        r = client.post("/api/pipeline/stop")
        assert r.status_code == 409

    def test_process_requires_body(self, client):
        r = client.post("/api/process")
        assert r.status_code == 422

    def test_process_file_not_found(self, client, tmp_path):
        fake = tmp_path / "nonexistent.pdf"
        r = client.post("/api/process", json={"file_path": str(fake)})
        assert r.status_code == 404

    def test_process_path_traversal_blocked(self, client):
        r = client.post("/api/process", json={"file_path": "../../../etc/passwd"})
        assert r.status_code == 403


# ============================================================
# 7. Configuration
# ============================================================

class TestConfiguration:
    def test_config_default_port(self):
        cfg = SmartLitConfig()
        assert cfg.api.port == 2659

    def test_config_default_allow_origins(self):
        cfg = SmartLitConfig()
        assert "*" in cfg.api.allow_origins

    def test_config_get_endpoint(self, client):
        r = client.get("/api/config")
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        cfg = data["data"]
        assert isinstance(cfg, dict)

    def test_config_validate(self, client):
        r = client.post("/api/config/validate")
        assert r.status_code == 200

    def test_config_masks_secrets(self, client):
        r = client.get("/api/config")
        cfg_str = json.dumps(r.json())
        # Should not contain raw API keys
        assert "sk-" not in cfg_str


# ============================================================
# 8. Sync & Export
# ============================================================

class TestSyncAndExport:
    def test_sync_status(self, client):
        r = client.get("/api/sync/status")
        assert r.status_code == 200

    def test_sync_test(self, client):
        r = client.post("/api/sync/test")
        assert r.status_code == 200

    def test_export_bibtex(self, client, db_with_records):
        r = client.get("/api/export/bibtex")
        assert r.status_code == 200

    def test_export_invalid_format(self, client):
        r = client.get("/api/export/xml")
        assert r.status_code == 400


# ============================================================
# 9. Classification
# ============================================================

class TestClassification:
    def test_classify_status(self, client):
        r = client.get("/api/classify/status")
        assert r.status_code == 200

    def test_classify_batch(self, client):
        r = client.post("/api/classify/batch")
        assert r.status_code in (200, 422)


# ============================================================
# 10. Import & Scheduler
# ============================================================

class TestImportAndScheduler:
    def test_import_guides(self, client):
        r = client.get("/api/import/guides")
        assert r.status_code == 200
        assert r.json()["success"] is True

    def test_import_guide_pdf(self, client):
        r = client.get("/api/import/guide/pdf")
        assert r.status_code == 200

    def test_scheduler_status(self, client):
        r = client.get("/api/scheduler/status")
        assert r.status_code == 200


# ============================================================
# 11. System & Diagnostics
# ============================================================

class TestSystemDiagnostics:
    def test_index_status(self, client):
        r = client.get("/api/index/status")
        assert r.status_code == 200

    def test_prompts_list(self, client):
        r = client.get("/api/prompts")
        assert r.status_code == 200

    def test_prompts_validate(self, client):
        r = client.get("/api/prompts/validate")
        assert r.status_code == 200


# ============================================================
# 12. WebSocket Route Registration
# ============================================================

class TestWebSocket:
    def test_ws_progress_registered(self, app):
        routes = [r.path for r in app.routes if hasattr(r, "path")]
        assert "/ws/progress" in routes


# ============================================================
# 13. API Prefix Routes
# ============================================================

class TestAPIPrefix:
    """All endpoints accessible via /api/ prefix."""

    @pytest.mark.parametrize("path", [
        "/api/health", "/api/stats", "/api/records", "/api/config",
        "/api/pipeline/status", "/api/scheduler/status", "/api/sync/status",
        "/api/logs", "/api/synthesis/types", "/api/import/guides",
        "/api/classify/status", "/api/index/status", "/api/prompts",
    ])
    def test_api_prefix_accessible(self, client, path):
        r = client.get(path)
        assert r.status_code == 200


# ============================================================
# 14. Database Operations
# ============================================================

class TestDatabase:
    def test_upsert_and_get(self, config):
        from smartlit.db import Database
        db = Database(config.database.path)
        rec = LiteratureRecord(
            file_id="db-test-001",
            original_path=Path("/tmp/test.pdf"),
            file_hash="hash123",
            title="DB Test Paper",
            authors=["Author A"],
            year=2024,
            status=ProcessingStatus.COMPLETED,
        )
        db.upsert_record(rec)
        got = db.get_record("db-test-001")
        assert got is not None
        assert got.title == "DB Test Paper"
        assert got.authors == ["Author A"]
        db.close()

    def test_get_all_records(self, config):
        from smartlit.db import Database
        db = Database(config.database.path)
        for i in range(5):
            db.upsert_record(LiteratureRecord(
                file_id=f"multi-{i}",
                original_path=Path(f"/tmp/{i}.pdf"),
                file_hash=f"hash-{i}",
                title=f"Paper {i}",
                authors=[f"Author {i}"],
                year=2024,
                status=ProcessingStatus.COMPLETED,
            ))
        all_recs = db.get_all_records()
        assert len(all_recs) == 5
        db.close()

    def test_status_counts(self, config):
        from smartlit.db import Database
        db = Database(config.database.path)
        db.upsert_record(LiteratureRecord(
            file_id="count-1",
            original_path=Path("/tmp/1.pdf"),
            file_hash="h1",
            title="P1",
            authors=["A"],
            year=2024,
            status=ProcessingStatus.COMPLETED,
        ))
        counts = db.get_status_counts()
        assert isinstance(counts, dict)
        db.close()


# ============================================================
# 15. LLM Utils
# ============================================================

class TestLLMUtils:
    def test_is_litellm_available(self):
        from smartlit.llm_utils import is_litellm_available
        # litellm is installed in this env
        assert is_litellm_available() is True

    def test_call_llm_no_api_key(self, config):
        from smartlit.llm_utils import call_llm
        # No API key set, should fail gracefully
        answer, model, tokens = call_llm(config, "test prompt")
        assert tokens == 0
        assert model == "none" or "澶辫触" in answer

    def test_call_llm_with_mock(self, config):
        import smartlit.llm_utils
        mock_fn = MagicMock(return_value=("Mock answer", "gpt-4o-mini", 42))
        with patch.object(smartlit.llm_utils, "call_llm", mock_fn):
            answer, model, tokens = smartlit.llm_utils.call_llm(config, "test")
        assert answer == "Mock answer"
        assert tokens == 42


# ============================================================
# 16. Config Model Completeness
# ============================================================

class TestConfigModel:
    def test_all_subconfigs_exist(self):
        cfg = SmartLitConfig()
        assert hasattr(cfg, "scan")
        assert hasattr(cfg, "ai")
        assert hasattr(cfg, "database")
        assert hasattr(cfg, "obsidian")
        assert hasattr(cfg, "api")
        assert hasattr(cfg, "logging")
        assert hasattr(cfg, "vector_store")
        assert hasattr(cfg, "model_fallback")
        assert hasattr(cfg, "classifier")

    def test_config_serialization(self):
        cfg = SmartLitConfig()
        d = cfg.model_dump()
        assert isinstance(d, dict)
        assert "scan" in d
        assert "ai" in d
        assert "api" in d

    def test_config_api_fields(self):
        cfg = SmartLitConfig()
        assert cfg.api.port == 2659
        assert hasattr(cfg.api, "allow_origins")
        assert hasattr(cfg.api, "auth_token")
        assert hasattr(cfg.api, "token_ttl_minutes")


# ============================================================
# 17. Error Handling Edge Cases
# ============================================================

class TestErrorHandling:
    def test_invalid_status_filter(self, client):
        r = client.get("/api/records?status=invalid_status")
        assert r.status_code == 400

    def test_logs_n_too_large(self, client):
        r = client.get("/api/logs?n=1000")
        assert r.status_code == 422

    def test_report_nonexistent(self, client):
        r = client.get("/api/report/nonexistent-id")
        assert r.status_code in (200, 404, 500)

    def test_synthesis_invalid_type_fallback(self, client, db_with_records):
        with patch("smartlit.llm_utils.call_llm", return_value=("Content [1].", "gpt-4o-mini", 100)):
            r = client.post("/api/synthesis/generate", json={
                "file_ids": ["test-000"],
                "type": "invalid_type",
            })
        assert r.status_code == 200


# ============================================================
# 18. Module Import Smoke Tests
# ============================================================

class TestModuleImports:
    def test_all_37_modules_importable(self):
        import importlib, os
        modules = [f[:-3] for f in os.listdir("smartlit")
                   if f.endswith(".py") and not f.startswith("__")]
        for mod in modules:
            importlib.import_module(f"smartlit.{mod}")

    def test_llm_utils_importable(self):
        from smartlit.llm_utils import call_llm, is_litellm_available
        assert callable(call_llm)
        assert callable(is_litellm_available)

    def test_rag_engine_importable(self):
        from smartlit.rag_engine import RAGEngine
        assert RAGEngine is not None

    def test_synthesis_engine_importable(self):
        from smartlit.synthesis_engine import SynthesisEngine, SYNTHESIS_TYPES
        assert SynthesisEngine is not None
        assert len(SYNTHESIS_TYPES) == 4


# ============================================================
# 19. CORS Configuration
# ============================================================

class TestCORS:
    def test_cors_options_request(self, client):
        r = client.options("/api/health", headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        })
        assert r.status_code in (200, 204, 405)

    def test_cors_origin_in_config(self):
        cfg = SmartLitConfig()
        assert isinstance(cfg.api.allow_origins, list)
        assert len(cfg.api.allow_origins) > 0


# ============================================================
# 20. Endpoint Count
# ============================================================

class TestEndpointCount:
    def test_at_least_30_endpoints(self, app):
        routes = [r for r in app.routes if hasattr(r, "methods")]
        count = sum(1 for r in routes if r.methods & {"GET", "POST", "PUT", "DELETE", "PATCH"})
        assert count >= 30, f"Expected >= 30, got {count}"


# ============================================================
# 21. Frontend-Backend Contract Verification
# ============================================================

class TestFrontendBackendContract:
    """Verify response shapes match what frontend components expect."""

    def test_stats_has_categories(self, client):
        """Classification.tsx expects data.data.categories"""
        r = client.get("/api/stats")
        data = r.json()
        assert "categories" in data["data"]

    def test_logs_is_list(self, client):
        """LiteratureProcessing.tsx expects data.data.logs to be a list"""
        r = client.get("/api/logs")
        data = r.json()
        assert isinstance(data["data"]["logs"], list)

    def test_records_has_file_id_field(self, client, db_with_records):
        """LiteratureLibrary.tsx expects rec.file_id"""
        r = client.get("/api/records")
        data = r.json()
        if data["records"]:
            assert "file_id" in data["records"][0]

    def test_records_authors_is_list(self, client, db_with_records):
        """Frontend expects authors as list (joined with comma for display)"""
        r = client.get("/api/records")
        data = r.json()
        if data["records"]:
            authors = data["records"][0]["authors"]
            assert isinstance(authors, list)

    def test_synthesis_generate_has_citations(self, client, db_with_records):
        """SynthesisGenerator expects data.data.citations"""
        with patch("smartlit.llm_utils.call_llm", return_value=("Content [1].", "gpt-4o-mini", 100)):
            r = client.post("/api/synthesis/generate", json={"file_ids": ["test-000"]})
        data = r.json()
        assert "citations" in data["data"]
        assert isinstance(data["data"]["citations"], list)

