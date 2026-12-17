"""Local product acceptance for textual DOCX and tables, with no model service."""
from pathlib import Path
import json

from docx import Document
from fastapi.testclient import TestClient
import pytest

from prompts.extraction_schemas import ExtractedKnowledge
from smartlit.api import create_app
from smartlit.config import SmartLitConfig
from smartlit.pipeline import Pipeline


def test_default_docx_route_preserves_chinese_and_table_without_inventing_pages(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    papers = tmp_path / "library"
    papers.mkdir()
    path = papers / "试验记录.docx"
    doc = Document()
    doc.add_heading("辖区泵站试验", level=1)
    doc.add_paragraph("原始结论：冬季运行保持稳定。")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "工况"
    table.cell(0, 1).text = "流量"
    table.cell(1, 0).text = "对照组"
    table.cell(1, 1).text = "42 L/s"
    doc.save(path)
    before = path.read_bytes()

    def unexpected_http(*_args, **_kwargs):
        pytest.fail("Local DOCX parsing must not contact another service")

    monkeypatch.setattr("requests.sessions.Session.request", unexpected_http)
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "records.sqlite3")
    cfg.scan.scan_dir = str(papers)
    cfg.obsidian.vault_path = str(tmp_path / "vault")
    cfg.vector_store.path = str(tmp_path / "index")
    cfg.classifier.use_llm = False
    pipe = Pipeline(config=cfg, output_dir=str(tmp_path / "parsed"))

    def model(_system, user):
        assert "冬季运行保持稳定" in user and "42 L/s" in user
        return ExtractedKnowledge(title="辖区泵站试验", abstract_zh="冬季运行保持稳定")

    monkeypatch.setattr(pipe.ai_engine, "_call_llm", model)
    try:
        with TestClient(create_app(config=cfg, pipeline=pipe)) as client:
            response = client.post("/api/process", json={"file_path": str(path)})
            assert response.status_code == 200
            stats = response.json()["stats"]
            assert stats["processed"] == stats["notes_generated"] == 1
            assert stats["converted"] == stats["validation_failed"] == 0
            record, = pipe.db.get_all_records()
            parsed = json.loads(record.mineru_output_path.read_text(encoding="utf-8"))
            assert parsed["metadata"]["backend"] == "markitdown"
            assert "原始结论：冬季运行保持稳定" in parsed["content"]
            # The DOCX has no marked header row. Preserve both rows as data.
            assert parsed["tables"][0]["headers"] == ["", ""]
            assert parsed["tables"][0]["rows"] == [["工况", "流量"], ["对照组", "42 L/s"]]
            assert parsed["page_texts"] == [] and parsed["source_pdf"] is None
            assert Path(record.original_path).read_bytes() == before
            note = record.obsidian_note_path.read_text(encoding="utf-8")
            assert "冬季运行保持稳定" in note and "试验记录.docx" in note
            assert "#page=" not in note
            rag = client.post("/api/rag/query", json={"question": "冬季运行保持稳定"}).json()["data"]
            assert rag["mode"] == "retrieval_only"
            assert rag["sources"][0]["file_id"] == record.file_id
            assert rag["sources"][0]["page"] is None
    finally:
        pipe.db.close()
        pipe.vector_store.close()
