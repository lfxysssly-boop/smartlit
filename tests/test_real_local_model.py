"""Opt-in product smoke against the installed/bound local CPU model; synthetic PDFs only."""

import json
import os
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from smartlit.ai_engine import AIEngine
from smartlit.api import create_app
from smartlit.config import SmartLitConfig
from smartlit.llm_utils import call_llm, local_openai_base
from smartlit.pipeline import Pipeline

LIVE_MODEL_URL = os.environ.get("SMARTLIT_TEST_LOCAL_MODEL_URL")
pytestmark = pytest.mark.skipif(
    not LIVE_MODEL_URL, reason="opt-in local model not configured"
)


def model_config(tmp_path):
    config = SmartLitConfig()
    assert local_openai_base(LIVE_MODEL_URL), (
        "The live test accepts only local loopback"
    )
    config.ai.api_base = LIVE_MODEL_URL
    config.ai.model = os.environ.get(
        "SMARTLIT_TEST_LOCAL_MODEL_NAME", "openai/qwen2.5-local"
    )
    config.ai.temperature = 0.0
    config.ai.max_retries = 1
    config.ai.cache_enabled = False
    config.ai.api_key_env = "SMARTLIT_LOCAL_TEST_KEY_NO_ACCOUNTS"
    config.scan.scan_dir = str(tmp_path / "papers")
    config.database.path = str(tmp_path / "records.db")
    config.obsidian.vault_path = str(tmp_path / "vault")
    config.vector_store.path = str(tmp_path / "vector")
    config.report.output_dir = str(tmp_path / "reports")
    config.classifier.use_llm = False
    return config


def test_live_exact_short_generation_and_structured_extraction(tmp_path):
    config = model_config(tmp_path)
    response = call_llm(
        config,
        "Reply with only the metal name. The synthetic probe was made of copper. Which metal was used?",
        temperature=0,
        max_tokens=12,
    )
    print("LIVE CHAT", response, flush=True)
    assert (
        response[1] == config.ai.model
        and response[2] > 0
        and "copper" in response[0].casefold()
    )
    engine = AIEngine(
        model=config.ai.model,
        api_base=config.ai.api_base,
        api_key_env=config.ai.api_key_env,
        max_retries=1,
        temperature=0,
    )
    result = engine.extract(
        "Title: Amber Calibration Study. Authors: Alice Example. Year: 2024. "
        "Abstract: Copper marker measured 37.6 degrees Celsius.",
        title="Amber Calibration Study",
        authors=["Alice Example"],
        year=2024,
    )
    assert result is not None and result.doi is None
    assert not any(finding.citations for finding in result.key_findings)
    print("LIVE STRUCTURED", result.model_dump_json(), flush=True)
    assert "Amber Calibration Study" in result.title
    assert result.year == 2024


def test_live_two_paper_pipeline_rag_and_synthesis(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = model_config(tmp_path)
    scan = Path(config.scan.scan_dir)
    scan.mkdir()
    for i, (title, text) in enumerate(
        [
            ("Amber Calibration Study", "Copper marker measured 37.6 degrees Celsius."),
            (
                "Beryl Controls Study",
                "Independent control marker measured 35.1 degrees Celsius.",
            ),
        ]
    ):
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text(
                (72, 72),
                f"{title}\nAuthor: Alice Example (2024).\nThis controlled study observed temperatures.",
            )
            pdf.new_page().insert_text((72, 72), f"Experiment results\n{text}")
            pdf.save(scan / f"study_{i}.pdf")
    pipeline = Pipeline(config=config, output_dir=str(tmp_path / "parsed"))
    with TestClient(create_app(config=config, pipeline=pipeline)) as client:
        for pdf_path in sorted(scan.glob("*.pdf")):
            res = client.post("/api/process", json={"file_path": str(pdf_path)})
            print("LIVE PROCESS", pdf_path.name, res.status_code, res.text, flush=True)
            assert res.status_code == 200
            assert res.json()["stats"]["processed"] == 1
        records = pipeline.db.get_all_records()
        assert len(records) == 2 and all(
            r.obsidian_note_path.is_file() for r in records
        )
        assert all(r.doi is None for r in records)
        for r in records:
            parsed = json.loads(Path(r.mineru_output_path).read_text())
            print("SAVED", r.title, r.file_id, len(parsed["page_texts"]), flush=True)
        query = client.post(
            "/api/rag/query",
            json={"question": "Copper marker", "top_k": 1, "generate": True},
        )
        data = query.json()["data"]
        print("LIVE RAG", json.dumps(data, ensure_ascii=False), flush=True)
        assert query.status_code == 200
        assert data["mode"] in {"generated", "retrieval_only"}
        source = data["sources"][0]
        assert source["page"] == 2 and source["pages"] == 2
        assert source["excerpt"].endswith(
            "Copper marker measured 37.6 degrees Celsius."
        )
        assert data["generation"]["model"] == config.ai.model
        assert data["generation"]["tokens_used"] > 0
        check = data["layers"]["fact_verification"]
        if data["mode"] == "generated":
            assert data["generation"]["status"] == "completed"
            assert (
                "37.6" in data["answer"] and data["citation_check"]["status"] == "valid"
            )
            assert check["evidence"]
            assert all(
                item["source"] == 1
                and item["quote"] in " ".join(source["excerpt"].split())
                for item in check["evidence"]
            )
            assert check.get("scope") == "text_match_only" or not check["verified"]
        else:
            assert data["generation"]["status"] == "rejected"
            assert data["generation"]["reason"] in {
                "missing_citations",
                "invalid_citations",
                "evidence_not_verified",
            }
            assert data["model"] == "none" and "37.6" not in data["answer"]
            assert not check["verified"]
        result = client.post(
            "/api/synthesis/generate",
            json={
                "file_ids": [r.file_id for r in records],
                "type": "method_comparison",
                "language": "en",
                "length": "short",
            },
        )
        syn = result.json()["data"]
        print("LIVE SYNTHESIS", json.dumps(syn, ensure_ascii=False), flush=True)
        assert result.status_code == 200 and syn["mode"] == "generated"
        assert len(syn["citations"]) == 2
        assert all(c["evidence"][1]["page"] == 2 for c in syn["citations"])
        assert "37.6" in syn["content"] and "35.1" in syn["content"]
        assert syn["citation_check"]["status"] == "valid"
        assert syn["verified"] is False
