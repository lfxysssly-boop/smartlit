"""Test offline OCR on image-only pages, never on a text-layer fixture."""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi.testclient import TestClient
import pymupdf
import pytest

from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding
from smartlit.api import create_app
from smartlit.config import SmartLitConfig
from smartlit.pdf_processor import PDFProcessor
from smartlit.pipeline import Pipeline


@pytest.fixture()
def scan(tmp_path):
    source = tmp_path / "Scan # proof.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page()  # Must not shift later citations even if cleaning removes it.
        for phrase in ("Amber pines stand beside the river.",
                       "Cobalt moss marks the stone bridge."):
            with pymupdf.open() as text_pdf:
                page = text_pdf.new_page()
                page.insert_text((72, 100), phrase, fontsize=26)
                png = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).tobytes("png")
            image_page = pdf.new_page()
            image_page.insert_image(image_page.rect, stream=png)
        pdf.save(source, deflate=True)
    with pymupdf.open(source) as pdf:
        assert len(pdf) == 3 and not any(page.get_text().strip() for page in pdf)
        assert pdf[1].get_images() and pdf[2].get_images()
    return source


def test_image_only_pdf_without_ocr_does_not_succeed(scan, tmp_path, monkeypatch):
    parser = PDFProcessor(output_dir=tmp_path / "parsed")
    # Pipeline's auto-detection can mutate this flag, but it is not local OCR opt-in.
    monkeypatch.setattr(parser._converter, "enable_ocr", True)
    assert parser.process(scan) is None
    assert not list((tmp_path / "parsed").glob("*.json"))


def test_explicit_ocr_missing_language_cannot_claim_success(scan, tmp_path, monkeypatch, caplog):
    folder = tmp_path / "tessdata"
    folder.mkdir()
    monkeypatch.setenv("TESSDATA_PREFIX", str(folder))
    monkeypatch.setenv("SMARTLIT_OCR_LANGUAGE", "eng")
    parser = PDFProcessor(output_dir=tmp_path / "parsed", enable_ocr=True)
    assert parser.process(scan) is None
    assert "OCR language data" in caplog.text
    assert not list((tmp_path / "parsed").glob("*.json"))


def test_pipeline_runs_real_local_ocr_and_cites_original_pages(scan, tmp_path, monkeypatch):
    configured = os.environ.get("SMARTLIT_TEST_OCR_TESSDATA")
    if not configured or not (Path(configured) / "eng.traineddata").is_file():
        pytest.skip("Set SMARTLIT_TEST_OCR_TESSDATA to a local directory with eng.traineddata")
    monkeypatch.setenv("TESSDATA_PREFIX", configured)
    monkeypatch.setenv("SMARTLIT_OCR_LANGUAGE", "eng")
    monkeypatch.chdir(tmp_path)

    def unexpected_http(*args, **kwargs):
        pytest.fail("Local OCR must run without sending documents or requesting models")

    monkeypatch.setattr("requests.sessions.Session.request", unexpected_http)
    cfg = SmartLitConfig()
    cfg.mineru.enable_ocr = True
    cfg.database.path = str(tmp_path / "library.sqlite")
    cfg.obsidian.vault_path = str(tmp_path / "vault")
    cfg.classifier.use_llm = False
    cfg.vector_store.enabled = False
    pipe = Pipeline(config=cfg, output_dir=str(tmp_path / "parsed"))
    saw_model_input = []

    def stub(_system_prompt, user_text):
        assert "Amber pines stand beside the river" in user_text
        assert "Cobalt moss marks the stone bridge" in user_text
        saw_model_input.append(user_text)
        return ExtractedKnowledge(
            title="Synthetic OCR paper",
            key_findings=[KeyFinding(statement="Page marker", evidence="Cobalt moss marks the stone bridge")],
        )

    monkeypatch.setattr(pipe.ai_engine, "_call_llm", stub)
    initial = scan.read_bytes()
    try:
        with TestClient(create_app(config=cfg, pipeline=pipe)) as client:
            response = client.post("/api/process", json={"file_path": str(scan)})
            assert response.status_code == 200
            assert response.json()["stats"]["processed"] == 1, response.text
        row, = pipe.db.get_all_records()
        parsed = json.loads(row.mineru_output_path.read_text(encoding="utf-8"))
        assert parsed["source_pdf"] == str(scan)
        assert parsed["metadata"]["pages"] == 3
        assert parsed["metadata"]["ocr_pages"] == [2, 3]
        assert parsed["metadata"]["ocr_engine"] == "tesseract"
        assert [(entry["page"], entry["text_source"]) for entry in parsed["page_texts"]] == [(2, "ocr"), (3, "ocr")]
        assert "Amber pines" in parsed["page_texts"][0]["text"]
        assert "Cobalt moss" in parsed["page_texts"][1]["text"]
        note = row.obsidian_note_path.read_text(encoding="utf-8")
        assert f"{scan.as_uri()}#page=2" in note
        assert f"发现 1：[第 3 页](<{scan.as_uri()}#page=3>)" in note
        assert f"{scan.as_uri()}#page=1" not in note
        assert scan.read_bytes() == initial and len(saw_model_input) == 1
    finally:
        pipe.db.close()
        pipe.vector_store.close()
