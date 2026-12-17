"""Round-trip real local bibliography records and tagged EndNote files."""
from __future__ import annotations

import re
from contextlib import closing

import bibtexparser
import pytest

from smartlit.db import Database
from smartlit.exporter import Exporter
from smartlit.import_hub import ImportHub
from smartlit.models import LiteratureRecord, ProcessingStatus


def test_bibtex_collision_is_unique_and_noncolliding_key_is_preserved(tmp_path):
    fixture = [
        ("paper-1", "土壤与光照", "张某", 2026),
        ("paper-2", "海风与湿度", "陈某", 2026),
        ("paper-3", "Local red pencil", "Alice Sample", 2024),
    ]
    with closing(Database(str(tmp_path / "bib.sqlite"))) as db:
        for key, title, author, year in fixture:
            db.upsert_record(LiteratureRecord(
                file_id=key, original_path=tmp_path / f"{key}.pdf", file_hash=key,
                title=title, authors=[author], year=year, status=ProcessingStatus.COMPLETED,
            ))
        out = tmp_path / "references.bib"
        exp = Exporter(db)

        def render_keys():
            assert exp.export_bibtex(out) == 3
            parsed = bibtexparser.loads(out.read_text(encoding="utf-8"))
            assert len(parsed.entries) == 3
            return {entry["title"]: entry["ID"] for entry in parsed.entries}

        keys = render_keys()
        assert keys.keys() == {row[1] for row in fixture}
        assert len(set(keys.values())) == 3
        assert all(re.fullmatch(r"[a-z0-9-]+", key) for key in keys.values())
        assert keys["Local red pencil"] == "sample2024local"
        assert render_keys() == keys


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_enw_imports_tagged_bibliography_and_preserves_multilingual_data(tmp_path, encoding):
    path = tmp_path / "文献参考.enw"
    path.write_text(
        "%0 Journal Article\n"
        "%A 陈某\n"
        "%A Sample, Alice\n"
        "%D 2026\n"
        "%T 海风与湿度\n"
        "%R 10.0000/synthetic\n"
        "%J Coastal measurements\n"
        "%V 42\n"
        "%N 2\n"
        "%P 11-23\n"
        "%X 第一行摘要\n"
        "  第二行摘要\n"
        "%K coastal\n"
        "%K 合成\n\n"
        "%0 Book\n"
        "%T 温室笔记\n"
        "%A 张某\n"
        "%I Local Press\n"
        "%@ 1234567890\n\n"
        "%0 Journal Article\n"
        "%A Missing title, should not import",
        encoding=encoding,
        newline="\r\n",
    )
    hub = ImportHub()
    assert hub.detect_format(path) == "enw"
    article, book = hub.scan_and_import(tmp_path)
    assert hub.get_stats().format_counts == {".enw": 2}
    assert article.to_dict() == {
        "title": "海风与湿度", "authors": ["陈某", "Sample, Alice"], "year": "2026",
        "doi": "10.0000/synthetic", "abstract": "第一行摘要\n第二行摘要", "keywords": ["coastal", "合成"],
        "journal": "Coastal measurements", "volume": "42", "issue": "2", "pages": "11-23",
        "publisher": None, "isbn": None, "url": None, "record_type": "journal article",
        "source_format": "endnote_tagged",
    }
    assert book.title == "温室笔记" and book.publisher == "Local Press" and book.isbn == "1234567890"


def test_ris_data_with_old_enw_extension_remains_readable(tmp_path):
    path = tmp_path / "legacy.enw"
    path.write_text("TY  - JOUR\nTI  - Ordinary RIS content\nER  - \n", encoding="utf-8")
    hub = ImportHub()
    assert hub.detect_format(path) == "ris"
    record, = hub.import_single(path)
    assert record.title == "Ordinary RIS content" and record.source_format == "ris"
