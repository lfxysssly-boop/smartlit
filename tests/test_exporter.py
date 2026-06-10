"""Tests for batch exporter (Task 21)."""
import csv
import json
import pytest
from pathlib import Path

from smartlit.db import Database
from smartlit.exporter import Exporter
from smartlit.models import LiteratureRecord, ProcessingStatus


@pytest.fixture
def db_with_records(tmp_path):
    db = Database(str(tmp_path / "test.db"))
    for i in range(3):
        rec = LiteratureRecord(
            file_id=f"file-{i}",
            original_path=Path(f"/fake/{i}.pdf"),
            file_hash=f"hash-{i}",
            title=f"Paper {i}",
            authors=[f"Author {i}A", f"Author {i}B"],
            year=2020 + i,
            doi=f"10.{i}/test" if i > 0 else None,
            status=ProcessingStatus.COMPLETED if i < 2 else ProcessingStatus.FAILED,
        )
        db.upsert_record(rec)
    return db


@pytest.fixture
def empty_db(tmp_path):
    return Database(str(tmp_path / "empty.db"))


def test_export_bibtex(db_with_records, tmp_path):
    exp = Exporter(db_with_records)
    out = tmp_path / "refs.bib"
    count = exp.export_bibtex(out)
    assert count == 3
    content = out.read_text(encoding="utf-8")
    assert "@article{" in content
    assert "Paper 0" in content
    assert "Author 0A" in content


def test_export_ris(db_with_records, tmp_path):
    exp = Exporter(db_with_records)
    out = tmp_path / "refs.ris"
    count = exp.export_ris(out)
    assert count == 3
    content = out.read_text(encoding="utf-8")
    assert "TY  - JOUR" in content
    assert "TI  - Paper 0" in content
    assert "ER  -" in content


def test_export_csv(db_with_records, tmp_path):
    exp = Exporter(db_with_records)
    out = tmp_path / "refs.csv"
    count = exp.export_csv(out)
    assert count == 3
    with out.open("r", encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = list(reader)
    assert rows[0] == ["file_id", "title", "authors", "year", "doi", "keywords", "status", "relevance_score", "research_tags", "quality_score", "needs_review"]
    assert len(rows) == 4  # header + 3 records


def test_export_json(db_with_records, tmp_path):
    exp = Exporter(db_with_records)
    out = tmp_path / "refs.json"
    count = exp.export_json(out)
    assert count == 3
    data = json.loads(out.read_text(encoding="utf-8"))
    assert len(data) == 3
    titles = {d["title"] for d in data}
    assert "Paper 0" in titles


def test_generate_report(db_with_records, tmp_path):
    exp = Exporter(db_with_records)
    out = tmp_path / "report.md"
    content = exp.generate_report(out)
    assert "SmartLit Processing Report" in content
    assert "completed" in content
    assert "failed" in content
    assert "Paper 0" in content


def test_export_empty_bibtex(empty_db, tmp_path):
    exp = Exporter(empty_db)
    out = tmp_path / "empty.bib"
    count = exp.export_bibtex(out)
    assert count == 0
    assert out.exists()


def test_export_empty_ris(empty_db, tmp_path):
    exp = Exporter(empty_db)
    out = tmp_path / "empty.ris"
    count = exp.export_ris(out)
    assert count == 0


def test_export_empty_csv(empty_db, tmp_path):
    exp = Exporter(empty_db)
    out = tmp_path / "empty.csv"
    count = exp.export_csv(out)
    assert count == 0
    with out.open("r", encoding="utf-8") as f:
        reader = csv.reader(f)
        rows = list(reader)
    assert rows[0][0] == "file_id"  # header exists


def test_export_empty_json(empty_db, tmp_path):
    exp = Exporter(empty_db)
    out = tmp_path / "empty.json"
    count = exp.export_json(out)
    assert count == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data == []


def test_report_empty(empty_db, tmp_path):
    exp = Exporter(empty_db)
    out = tmp_path / "report.md"
    content = exp.generate_report(out)
    assert "SmartLit" in content
    assert "0" in content
