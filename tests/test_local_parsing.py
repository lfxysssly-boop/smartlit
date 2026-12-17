"""Offline document routing and synthetic PDF acceptance (no model or provider)."""
import json
from pathlib import Path

import fitz
import pytest
from pydantic import ValidationError

from prompts.extraction_schemas import ExtractedKnowledge
from smartlit.config import MinerUConfig, SmartLitConfig, load_config
from smartlit.markdown_converter import ConversionResult, MarkdownConverter
from smartlit.models import ProcessingStatus
from smartlit.pdf_processor import PDFProcessor
from smartlit.pipeline import Pipeline


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SMARTLIT_MINERU_BACKEND", raising=False)
    monkeypatch.delenv("MINERU_API_TOKEN", raising=False)

    def unexpected_http(*args, **kwargs):
        pytest.fail("Local parsing must not contact an HTTP provider")

    monkeypatch.setattr("requests.sessions.Session.request", unexpected_http)


@pytest.fixture
def pdf(tmp_path):
    papers = tmp_path / "papers"
    papers.mkdir()
    path = papers / "synthetic.pdf"
    with fitz.open() as document:
        page = document.new_page()
        page.insert_text((72, 90), "Local parsing fixture: SMLT-2718. No external data or services.")
        document.save(path)
    return path


def test_new_installation_uses_local_parser(pdf):
    config = load_config(Path(__file__).resolve().parents[1] / "config.default.yaml")
    assert config.mineru.backend == SmartLitConfig().mineru.backend == "markitdown"
    assert not config.mineru.allow_cloud_upload
    assert not SmartLitConfig().mineru.allow_cloud_upload
    parsed = PDFProcessor().process(pdf)
    assert parsed is not None
    assert parsed.metadata["backend"] == "markitdown"
    assert "SMLT-2718" in parsed.content


@pytest.mark.parametrize("backend", ["cloud_agent", "cloud_v4"])
def test_backend_and_token_alone_are_not_upload_consent(pdf, backend, monkeypatch):
    monkeypatch.setenv("SMARTLIT_MINERU_BACKEND", backend)
    monkeypatch.setenv("MINERU_API_TOKEN", "synthetic")
    config = SmartLitConfig()
    config.mineru.auto_fallback = False
    pipe = Pipeline(config=config, vault_path="vault")
    try:
        assert pipe.pdf_processor.process(pdf) is None
    finally:
        pipe.db.close()


def test_legacy_config_can_fall_back_to_local(pdf, monkeypatch):
    Path("legacy.yaml").write_text("mineru:\n  backend: cloud_agent\n", encoding="utf-8")
    monkeypatch.setattr(MarkdownConverter, "_convert_local_cli", lambda self, path: None)
    pipe = Pipeline(config=load_config("legacy.yaml"), vault_path="vault")
    try:
        parsed = pipe.pdf_processor.process(pdf)
        assert parsed is not None
        assert parsed.metadata["fallback_to"] == "markitdown"
        assert "SMLT-2718" in parsed.content
    finally:
        pipe.db.close()


def test_office_override_also_requires_consent(tmp_path):
    doc = tmp_path / "synthetic.docx"
    doc.write_bytes(b"test")
    converter = MarkdownConverter(preferred_backend_for_office="cloud_agent", auto_fallback=False)
    assert converter.convert(doc) is None


def test_non_boolean_consent_is_rejected():
    with pytest.raises(ValidationError):
        MinerUConfig(allow_cloud_upload="true")


def test_local_failure_never_selects_cloud_even_with_permission(pdf, monkeypatch):
    def unavailable(path):
        raise ImportError("Local parser not installed")

    converter = MarkdownConverter(backend="local_python", allow_cloud_upload=True)
    monkeypatch.setattr(converter, "_convert_local_python", unavailable)
    monkeypatch.setattr(converter, "_convert_local_cli", lambda path: None)
    parsed = converter.convert(pdf)
    assert parsed is not None
    assert parsed.metadata["fallback_to"] == "markitdown"
    assert parsed.output_path.read_text(encoding="utf-8") == parsed.markdown


def test_explicit_upload_permission_propagates_to_parser(pdf, monkeypatch):
    config = SmartLitConfig(mineru={"backend": "cloud_agent", "allow_cloud_upload": True})
    pipe = Pipeline(config=config, vault_path="vault")
    try:
        def simulate_cloud(path):
            return ConversionResult("opted-in result", {"backend": "cloud_agent"})

        monkeypatch.setattr(pipe.pdf_processor._converter, "_convert_cloud_agent", simulate_cloud)
        assert pipe.pdf_processor.process(pdf).content == "opted-in result"
    finally:
        pipe.db.close()


def test_pipeline_reads_pdf_and_writes_note_without_live_ai(pdf, monkeypatch):
    config = SmartLitConfig()
    config.vector_store.enabled = False
    config.classifier.use_llm = False
    pipe = Pipeline(config=config, scan_dir=str(pdf.parent), vault_path="vault")

    def extract(*, content, **kwargs):
        assert "SMLT-2718" in content
        return ExtractedKnowledge(title="Local parsing fixture", authors=["Synthetic author"])

    monkeypatch.setattr(pipe.ai_engine, "extract", extract)
    try:
        stats = pipe.run()
        assert stats["scanned"] == stats["processed"] == stats["notes_generated"] == 1
        assert stats["failed"] == 0
        record, = pipe.db.get_all_records()
        assert record.status == ProcessingStatus.COMPLETED
        assert "Local parsing fixture" in record.obsidian_note_path.read_text(encoding="utf-8")
        data = json.loads(record.mineru_output_path.read_text(encoding="utf-8"))
        assert data["metadata"]["backend"] == "markitdown"
        assert "SMLT-2718" in data["content"]
    finally:
        pipe.db.close()


@pytest.mark.parametrize("method", ["_convert_cloud_agent", "_convert_cloud_v4", "_upload_for_url"])
def test_direct_upload_helpers_require_consent(pdf, method):
    converter = MarkdownConverter(api_token="synthetic")
    with pytest.raises(PermissionError, match="allow_cloud_upload"):
        getattr(converter, method)(pdf)


def test_disabled_mineru_cannot_send_documents(pdf):
    config = SmartLitConfig(mineru={
        "enabled": False, "backend": "cloud_agent", "allow_cloud_upload": True,
        "auto_fallback": False,
    })
    pipe = Pipeline(config=config, vault_path="vault")
    try:
        assert pipe.pdf_processor.process(pdf) is None
    finally:
        pipe.db.close()
