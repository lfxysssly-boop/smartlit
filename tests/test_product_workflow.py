"""Functional desktop workflows with generated PDFs and a deterministic AI boundary."""
import csv
import io
import json
import os
from pathlib import Path
from runpy import run_path

from fastapi.testclient import TestClient
import pymupdf
import pytest
import yaml

from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding
from smartlit.api import create_app
from smartlit.config import SmartLitConfig
from smartlit.models import ProcessingStatus
from smartlit.pipeline import Pipeline


def _make_pdf(path: Path, title: str, *, blank_first=False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as doc:
        if blank_first:
            doc.new_page()
        for article_text in (
            "The amber apparatus trial sampled six thermal probes.",
            "Independent verification placed the copper calibration marker at 37.6 degrees.",
        ):
            page = doc.new_page()
            page.insert_text((72, 90), title, fontsize=16)
            page.insert_text((72, 124), article_text, fontsize=11)
        doc.save(path)
    return path


@pytest.fixture
def desktop(tmp_path, monkeypatch, request):
    monkeypatch.chdir(tmp_path)

    def unexpected_http(*_args, **_kwargs):
        pytest.fail("Desktop acceptance is offline and must not call an HTTP provider")

    monkeypatch.setattr("requests.sessions.Session.request", unexpected_http)
    cfg = SmartLitConfig()
    cfg.scan.scan_dir = str(tmp_path / "library")
    cfg.obsidian.vault_path = str(tmp_path / "vault")
    cfg.database.path = str(tmp_path / "library.sqlite3")
    cfg.vector_store.enabled = False
    if hasattr(request, "param"):
        cfg.ai.max_concurrent = request.param
    cfg.classifier.use_llm = False
    Path(cfg.scan.scan_dir).mkdir()
    pipe = Pipeline(config=cfg, output_dir=str(tmp_path / "parsed"))
    extracted = []

    def fixture_model(_system_prompt, user_content):
        """Exercise prompt generation and structured handling; only substitute the model."""
        evidence = "copper calibration marker at 37.6 degrees"
        assert evidence in user_content
        for name, year in (
            ("Amber Controls Study", 2019),
            ("Amber Design Study", 2021),
            ("Amber Verification Study", 2021),
            ("Sibling Study", 2022),
        ):
            if name in user_content:
                extracted.append(name)
                return ExtractedKnowledge(
                    title=name, authors=["Test Researcher"], year=year,
                    abstract_zh="Thermal probe calibration.",
                    key_findings=[KeyFinding(statement=evidence, evidence=evidence)],
                    keywords=["engineering"],
                )
        pytest.fail("Model double did not receive a recognized synthetic paper")

    monkeypatch.setattr(pipe.ai_engine, "_call_llm", fixture_model)
    with TestClient(create_app(config=cfg, pipeline=pipe), raise_server_exceptions=False) as client:
        yield client, pipe, extracted
    pipe.db.close()
    pipe.vector_store.close()


def test_selected_file_never_processes_sibling(desktop, tmp_path):
    client, pipe, extracted = desktop
    target = _make_pdf(tmp_path / "papers" / "selected.pdf", "Amber Controls Study")
    _make_pdf(target.with_name("sibling.pdf"), "Sibling Study")
    response = client.post("/api/process", json={"file_path": str(target)})
    assert response.status_code == 200
    stats = response.json()["stats"]
    assert stats["scanned"] == stats["processed"] == 1
    assert extracted == ["Amber Controls Study"]
    record, = pipe.db.get_all_records()
    assert record.original_path == target
    assert client.get(f"/api/status/{record.file_id}").json()["status"] == "completed"
    duplicate = client.post("/api/process", json={"file_path": str(target)}).json()["stats"]
    assert duplicate["skipped_duplicates"] == 1
    assert duplicate["processed"] == 0
    assert len(extracted) == 1


def test_directory_scan_filters_retained_records_and_exports(desktop, tmp_path):
    client, pipe, _ = desktop
    folder = tmp_path / "explicit"
    _make_pdf(folder / "01.pdf", "Amber Controls Study")
    _make_pdf(folder / "02.pdf", "Amber Design Study")
    _make_pdf(folder / "03.pdf", "Amber Verification Study")
    _make_pdf(tmp_path / "library" / "default.pdf", "Sibling Study")
    r = client.post("/api/import/scan", json={"scan_dir": str(folder)})
    assert r.status_code == 200
    assert r.json()["success"] is True
    assert r.json()["data"]["scanned"] == r.json()["data"]["processed"] == 3
    assert r.json()["data"]["failed"] == 0
    assert not any(r.title == "Sibling Study" for r in pipe.db.get_all_records())

    all_records = client.get("/api/records").json()
    categories = {r["category"] for r in all_records["records"] if r["year"] == 2021}
    assert len(categories) == 1 and None not in categories
    category, = categories
    page = client.get("/api/records", params={
        "search": "AMBER", "year": 2021, "category": category, "page": 2, "page_size": 1
    }).json()
    assert page["total"] == 2 and len(page["records"]) == 1 and page["records"][0]["year"] == 2021
    assert client.get("/api/records", params={"search": "absent"}).json()["total"] == 0
    assert client.get("/api/records", params={"category": "absent"}).json()["total"] == 0
    assert client.get("/api/records", params={"search": "test researcher"}).json()["total"] == 3

    csv_export = client.get("/api/export/csv")
    assert csv_export.status_code == 200
    assert "attachment" in csv_export.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(csv_export.text)))
    assert {r["title"] for r in rows} == {"Amber Controls Study", "Amber Design Study", "Amber Verification Study"}
    bib_export = client.get("/api/export/bibtex")
    assert bib_export.status_code == 200
    assert "Amber Verification Study" in bib_export.text


def test_empty_and_missing_directories_do_not_report_import(desktop, tmp_path):
    client, _, _ = desktop
    r = client.post("/api/import/scan")
    assert r.status_code == 200
    assert r.json()["data"]["scanned"] == r.json()["data"]["processed"] == 0
    assert client.post("/api/import/scan", json={"scan_dir": str(tmp_path / "missing")}).status_code == 404


def test_notes_link_to_true_source_pages_not_cleaned_renumbering(desktop, tmp_path):
    client, pipe, extracted = desktop
    path = _make_pdf(tmp_path / "papers" / "Study # 1.pdf", "Amber Controls Study", blank_first=True)
    before = path.read_bytes()
    response = client.post("/api/process", json={"file_path": str(path)})
    assert response.status_code == 200
    assert extracted == ["Amber Controls Study"], response.text
    record, = pipe.db.get_all_records()
    assert record.status == ProcessingStatus.COMPLETED
    note = record.obsidian_note_path.read_text(encoding="utf-8")
    parsed = json.loads(record.mineru_output_path.read_text(encoding="utf-8"))
    assert parsed["source_pdf"] == str(path)
    assert parsed["metadata"]["pages"] == 3
    assert [entry["page"] for entry in parsed["page_texts"]] == [2, 3]
    assert "six thermal probes" in parsed["page_texts"][0]["text"]
    assert "37.6 degrees" in parsed["page_texts"][1]["text"]
    assert "37.6 degrees" in note
    assert f"{path.as_uri()}#page=2" in note and f"{path.as_uri()}#page=3" in note
    assert f"{path.as_uri()}#page=1" not in note
    assert record.original_path.read_bytes() == before
    assert f"发现 1：[第 3 页](<{path.as_uri()}#page=3>)" in note
    report = client.get(f"/api/report/{record.file_id}")
    assert report.status_code == 200
    assert report.json()["data"]["conversion"]["status"] == "success"
    assert report.json()["data"]["original_format"] == ".pdf"


def test_manual_caj_stub_is_not_processed_as_a_paper(desktop, tmp_path, monkeypatch):
    client, pipe, _ = desktop
    # Header-only case tests failure and manual guidance, never conversion fidelity.
    unsupported = tmp_path / "manual-needed.caj"
    unsupported.write_bytes(b"CAJ\x00" + bytes(64))
    pipe.config.validation.min_file_size_kb = 1
    monkeypatch.setattr(pipe.format_converter, "_find_caj2pdf", lambda: None)
    monkeypatch.setattr(pipe.format_converter, "_find_libreoffice", lambda: None)
    attempted = []

    def fake_successful_model(_system, _content):
        attempted.append(True)
        return ExtractedKnowledge(title="Not paper content")

    monkeypatch.setattr(pipe.ai_engine, "_call_llm", fake_successful_model)
    result = client.post("/api/process", json={"file_path": str(unsupported)})
    assert result.status_code == 200
    counts = result.json()["stats"]
    assert counts["scanned"] == counts["failed"] == counts["needs_manual"] == 1
    assert counts["processed"] == counts["notes_generated"] == 0
    [record] = pipe.db.get_all_records()
    assert record.status == ProcessingStatus.FAILED
    assert record.obsidian_note_path is None and not attempted
    assert "manual" in record.error_message.lower()
    report = client.get(f"/api/report/{record.file_id}")
    assert report.status_code == 200
    assert report.json()["data"]["conversion"]["status"] == "needs_manual"


def test_batch_only_processes_listed_items_and_reuses_local_service(desktop, tmp_path):
    client, pipe, extracted = desktop
    source = tmp_path / "siblings"
    first = _make_pdf(source / "first.pdf", "Amber Controls Study")
    second = _make_pdf(source / "second.pdf", "Amber Design Study")
    _make_pdf(source / "third.pdf", "Sibling Study")
    response = client.post("/api/process/batch", json={
        "file_paths": [str(first), str(source / "missing.pdf"), str(second)],
    })
    assert response.status_code == 200
    first_item, missing_item, second_item = response.json()["results"]
    assert missing_item["status"] == "not_found"
    assert [r["stats"]["processed"] for r in (first_item, second_item)] == [1, 1]
    assert extracted == ["Amber Controls Study", "Amber Design Study"]
    assert len(pipe.db.get_all_records()) == 2


@pytest.mark.skipif(not os.environ.get("SMARTLIT_TEST_CAJ2PDF"), reason="Requires a reviewed local caj2pdf executable")
def test_canonical_caj_converts_parses_and_links_original_pages(desktop, tmp_path, monkeypatch):
    client, pipe, _ = desktop
    fixture = Path(__file__).with_name("fixtures") / "generated_caj.py"
    make_caj = run_path(str(fixture))["make_caj"]

    path = tmp_path / "samples" / "generated.caj"
    path.parent.mkdir()
    make_caj(path)
    before = path.read_bytes()
    assert before[:4] == b"CAJ\0" and b"%PDF-" not in before
    pipe.format_converter.config.caj2pdf_path = os.environ["SMARTLIT_TEST_CAJ2PDF"]

    def fixture_model(_system, user_content):
        assert "amber river" in user_content and "cedar bridge" in user_content
        return ExtractedKnowledge(
            title="Synthetic CAJ conversion", authors=["Test Researcher"],
            key_findings=[KeyFinding(statement="Page two", evidence="Synthetic CAJ second page: cedar bridge")],
        )

    monkeypatch.setattr(pipe.ai_engine, "_call_llm", fixture_model)
    result = client.post("/api/process", json={"file_path": str(path)})
    assert result.status_code == 200
    assert result.json()["stats"]["scanned"] == result.json()["stats"]["converted"] == 1
    assert result.json()["stats"]["processed"] == result.json()["stats"]["notes_generated"] == 1
    assert result.json()["stats"]["failed"] == 0
    [record] = pipe.db.get_all_records()
    parsed = json.loads(record.mineru_output_path.read_text(encoding="utf-8"))
    converted_pdf = Path(parsed["source_pdf"])
    assert converted_pdf != path
    with pymupdf.open(converted_pdf) as converter_output:
        assert len(converter_output) == 2
        assert "amber river" in converter_output[0].get_text()
        assert "cedar bridge" in converter_output[1].get_text()
    assert parsed["page_texts"][0]["page"] == 1
    assert "amber river" in parsed["page_texts"][0]["text"]
    assert parsed["page_texts"][1]["page"] == 2
    assert "cedar bridge" in parsed["page_texts"][1]["text"]
    note = record.obsidian_note_path.read_text(encoding="utf-8")
    assert f"{converted_pdf.as_uri()}#page=2" in note
    assert path.read_bytes() == before


def test_equal_basenames_keep_distinct_on_disk_evidence(desktop, tmp_path):
    client, pipe, _ = desktop
    root = tmp_path / "collection"
    first = _make_pdf(root / "01" / "study.pdf", "Amber Controls Study")
    second = _make_pdf(root / "02" / "study.pdf", "Amber Design Study")
    response = client.post("/api/import/scan", json={"scan_dir": str(root)})
    assert response.status_code == 200
    assert response.json()["data"]["processed"] == 2
    reports = {}
    for record in pipe.db.get_all_records():
        report = client.get(f"/api/report/{record.file_id}").json()["data"]
        persisted = json.loads(record.mineru_output_path.read_text(encoding="utf-8"))
        assert persisted["source_pdf"] == str(record.original_path)
        assert record.title in persisted["content"]
        artifact = Path(report["final"]["path"])
        with pymupdf.open(artifact) as cleaned:
            assert record.title in cleaned[0].get_text()
        reports[record.original_path] = artifact
    assert reports[first] != reports[second]


def test_processing_two_files_indexes_page_text_then_rebuilds(desktop, tmp_path):
    client, pipe, _ = desktop
    pipe.config.vector_store.enabled = True
    library = tmp_path / "papers"
    first = _make_pdf(library / "first.pdf", "Amber Controls Study")
    second = _make_pdf(library / "second.pdf", "Amber Design Study")
    for path in (first, second):
        result = client.post("/api/process", json={"file_path": str(path)})
        assert result.status_code == 200
        assert result.json()["stats"]["processed"] == 1
    [item] = [r for r in pipe.db.get_all_records() if r.original_path == second]
    question = {
        "question": "Amber Design Study copper calibration marker 37.6",
        "scope": item.category,
        "top_k": 3,
    }
    found = client.post("/api/rag/query", json=question)
    assert found.status_code == 200
    proof = found.json()["data"]
    assert proof["mode"] == "retrieval_only" and proof["model"] == "none"
    assert proof["sources"]
    hit = proof["sources"][0]
    assert (hit["file_id"], hit["page"], hit["pages"]) == (item.file_id, 2, 2)
    assert "37.6 degrees" in hit["excerpt"]
    assert "path" not in hit and "source_file" not in hit
    rebuilt = client.post("/api/index/rebuild").json()["data"]
    assert rebuilt["records"] == 2 and rebuilt["rebuilt"] == 4
    assert client.post("/api/rag/query", json=question).json()["data"]["sources"][0] == hit
    progress = client.get("/api/pipeline/status").json()["data"]
    assert progress["state"] == "idle"
    assert progress["progress"]["completed"] == 1 and progress["progress"]["pending"] == 0


def test_explicit_rebuild_purges_an_orphaned_index_with_no_records(desktop):
    client, pipe, _ = desktop
    pipe.vector_store.add_documents(
        ["old-fragment"], ["Archived orphan evidence"], [{"title": "Removed paper"}],
    )
    question = {"question": "Archived orphan evidence"}
    assert client.post("/api/rag/query", json=question).json()["data"]["sources"]
    response = client.post("/api/index/rebuild")
    assert response.status_code == 200 and response.json()["data"]["records"] == 0
    assert client.post("/api/rag/query", json=question).json()["data"]["sources"] == []


def test_parallel_writes_for_same_title_do_not_overwrite_another_source(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from smartlit.obsidian_output import ObsidianWriter

    writer = ObsidianWriter(str(tmp_path / "vault"))
    render = writer._render_content
    ready_to_write = Barrier(2)

    def render_together(*args, **kwargs):
        result = render(*args, **kwargs)
        ready_to_write.wait(timeout=5)
        return result

    monkeypatch.setattr(writer, "_render_content", render_together)
    titles = [tmp_path / "a.pdf", tmp_path / "b.pdf"]
    with ThreadPoolExecutor(2) as executor:
        futures = [
            executor.submit(
                writer.write,
                ExtractedKnowledge(title="Equivalent title", abstract_zh=source.name),
                source,
            )
            for source in titles
        ]
    paths = [f.result() for f in futures]
    assert paths[0] != paths[1]
    for note, source in zip(paths, titles):
        frontmatter = note.read_text(encoding="utf-8").split("---", 2)[1]
        assert yaml.safe_load(frontmatter)["source_file"] == str(source)


def test_unconfigured_ai_cannot_claim_a_note_was_generated(desktop, tmp_path, monkeypatch):
    from smartlit.ai_engine import AIEngine

    client, pipe, _ = desktop
    monkeypatch.delenv(pipe.config.ai.api_key_env, raising=False)
    monkeypatch.setattr(pipe.ai_engine, "_call_llm", AIEngine._call_llm.__get__(pipe.ai_engine))
    path = _make_pdf(tmp_path / "unconfigured.pdf", "Amber Controls Study")
    body = client.post("/api/process", json={"file_path": str(path)}).json()
    assert body["status"] == "failed"
    assert body["stats"]["failed"] == 1 and body["stats"]["notes_generated"] == 0
    record, = pipe.db.get_all_records()
    assert record.mineru_output_path.is_file()
    assert record.obsidian_note_path is None
    assert record.status == ProcessingStatus.FAILED and "extraction" in record.error_message.lower()
    assert client.get(f"/api/report/{record.file_id}").json()["data"]["conversion"]["status"] == "failed"


@pytest.mark.parametrize("desktop", [5], indirect=True)
def test_import_with_legacy_concurrency_has_no_shared_sqlite_writers(desktop, tmp_path, monkeypatch):
    import threading
    import time

    client, pipe, _ = desktop
    source = tmp_path / "explicit"
    for i in range(12):
        path = _make_pdf(source / f"{i:02d}" / "record.pdf", "Amber Controls Study")
        with pymupdf.open(path) as doc:
            doc[1].insert_text((72, 155), f"Independent fixture {i:02d}")
            doc.saveIncr()

    original = pipe._process_single
    active = peak = 0
    lock = threading.Lock()

    def observe(*args):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            time.sleep(0.03)
            return original(*args)
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(pipe, "_process_single", observe)
    r = client.post("/api/import/scan", json={"scan_dir": str(source)})
    assert peak == 1
    assert r.status_code == 200 and r.json()["data"]["processed"] == 12
    assert r.json()["data"]["failed"] == 0
    assert client.get("/api/records", params={"status": "completed"}).json()["total"] == 12
    assert client.get("/api/pipeline/status").json()["data"]["progress"]["completed"] == 12


def test_two_requests_share_the_service_without_simultaneous_pipeline_writes(desktop, tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier, Lock
    import time

    client, pipe, _ = desktop
    files = [
        _make_pdf(tmp_path / "a.pdf", "Amber Controls Study"),
        _make_pdf(tmp_path / "b.pdf", "Amber Design Study"),
    ]
    busy = peak = 0
    lock = Lock()
    start = Barrier(2)
    original = pipe._process_single

    def observe(*args):
        nonlocal busy, peak
        with lock:
            busy += 1
            peak = max(peak, busy)
        try:
            time.sleep(0.12)
            return original(*args)
        finally:
            with lock:
                busy -= 1

    def post(file):
        start.wait(timeout=5)
        return client.post("/api/process", json={"file_path": str(file)})

    monkeypatch.setattr(pipe, "_process_single", observe)
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(post, files))
    assert peak == 1
    assert all(r.status_code == 200 and r.json()["stats"]["processed"] == 1 for r in replies)
    assert client.get("/api/records", params={"status": "completed"}).json()["total"] == 2


def test_relative_index_directories_are_independent(tmp_path, monkeypatch):
    from smartlit.vector_store import VectorStore

    a, b = tmp_path / "a", tmp_path / "b"
    for path in (a, b):
        path.mkdir()
    monkeypatch.chdir(a)
    first = VectorStore("same-index")
    first.add_documents(["one"], ["first library"])
    monkeypatch.chdir(b)
    fresh = VectorStore("same-index")
    try:
        assert fresh.count() == 0
        fresh.add_documents(["two"], ["second library"])
        assert fresh.query("first library")[0]["id"] != "one"
        assert first.count() == 1
        assert first.query("first library")[0]["id"] == "one"
    finally:
        fresh.close()
        first.close()
