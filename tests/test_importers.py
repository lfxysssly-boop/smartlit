"""Tests for smartlit.importers (Phase 2.2 T2.5+T2.6)."""
from __future__ import annotations

import csv
import textwrap
from pathlib import Path
from unittest.mock import patch

import pytest

from smartlit.importers import (
    BibTeXImporter,
    CSVImporter,
    EndNoteXMLImporter,
    ImportedRecord,
    RISImporter,
    get_importer,
    import_file,
)


# --- Fixtures ---

@pytest.fixture
def tmp_dir(tmp_path):
    return tmp_path


@pytest.fixture
def ris_file(tmp_dir):
    content = textwrap.dedent("""\
        TY  - JOUR
        TI  - Deep Learning for NLP
        AU  - Smith, John
        AU  - Doe, Jane
        PY  - 2024
        DO  - 10.1234/dlnlp
        AB  - A survey of deep learning methods.
        KW  - deep learning
        KW  - NLP
        JO  - Journal of AI
        VL  - 10
        IS  - 2
        SP  - 100
        EP  - 120
        ER  -

        TY  - CONF
        TI  - Transformer Architecture
        AU  - Zhang, Wei
        PY  - 2023
        DO  - 10.5678/ta
        AB  - Novel transformer design.
        KW  - transformer
        JO  - ICML
        ER  -
    """)
    p = tmp_dir / "test.ris"
    p.write_text(content, encoding="utf-8")
    return p


@pytest.fixture
def bib_file(tmp_dir):
    content = textwrap.dedent("""\
        @article{smith2024,
            author = {Smith, John and Doe, Jane},
            title = {Deep Learning for NLP},
            year = {2024},
            doi = {10.1234/dlnlp},
            abstract = {A survey of deep learning methods.},
            keywords = {deep learning, NLP},
            journal = {Journal of AI},
            volume = {10},
            number = {2},
            pages = {100--120},
        }

        @inproceedings{zhang2023,
            author = {Zhang, Wei},
            title = {Transformer Architecture},
            year = {2023},
            doi = {10.5678/ta},
            abstract = {Novel transformer design.},
            keywords = {transformer},
            booktitle = {ICML},
        }
    """)
    p = tmp_dir / "test.bib"
    p.write_text(content, encoding="utf-8")
    return p


@pytest.fixture
def xml_file(tmp_dir):
    content = textwrap.dedent("""\
        <?xml version="1.0" encoding="UTF-8"?>
        <records>
          <record>
            <contributors>
              <contributor><author>Smith, John</author></contributor>
              <contributor><author>Doe, Jane</author></contributor>
            </contributors>
            <titles><title>Deep Learning for NLP</title></titles>
            <dates><year>2024</year></dates>
            <doi>10.1234/dlnlp</doi>
            <abstract>A survey of deep learning methods.</abstract>
            <keywords><keyword>deep learning</keyword><keyword>NLP</keyword></keywords>
            <periodical><full-title>Journal of AI</full-title></periodical>
            <volume>10</volume>
            <issue>2</issue>
            <pages>100-120</pages>
          </record>
        </records>
    """)
    p = tmp_dir / "test.xml"
    p.write_text(content, encoding="utf-8")
    return p


@pytest.fixture
def csv_file(tmp_dir):
    p = tmp_dir / "test.csv"
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Title", "Authors", "Year", "DOI", "Keywords", "Abstract"])
        writer.writerow([
            "Deep Learning for NLP",
            "Smith, John; Doe, Jane",
            "2024",
            "10.1234/dlnlp",
            "deep learning; NLP",
            "A survey of deep learning methods.",
        ])
        writer.writerow([
            "Transformer Architecture",
            "Zhang, Wei",
            "2023",
            "10.5678/ta",
            "transformer",
            "Novel transformer design.",
        ])
    return p


@pytest.fixture
def empty_ris(tmp_dir):
    p = tmp_dir / "empty.ris"
    p.write_text("", encoding="utf-8")
    return p


@pytest.fixture
def no_title_ris(tmp_dir):
    content = textwrap.dedent("""\
        TY  - JOUR
        AU  - Smith, John
        PY  - 2024
        ER  -
    """)
    p = tmp_dir / "notitle.ris"
    p.write_text(content, encoding="utf-8")
    return p


# --- RISImporter Tests ---

class TestRISImporter:
    def test_can_import_ris(self):
        imp = RISImporter()
        assert imp.can_import(Path("test.ris"))
        assert imp.can_import(Path("test.enw"))
        assert not imp.can_import(Path("test.bib"))
        assert not imp.can_import(Path("test.pdf"))

    def test_import_ris(self, ris_file):
        imp = RISImporter()
        records = imp.import_file(ris_file)
        assert len(records) == 2
        assert records[0].title == "Deep Learning for NLP"
        assert records[0].authors == ["Smith, John", "Doe, Jane"]
        assert records[0].year == "2024"
        assert records[0].doi == "10.1234/dlnlp"
        assert records[0].abstract == "A survey of deep learning methods."
        assert records[0].keywords == ["deep learning", "NLP"]
        assert records[0].journal == "Journal of AI"
        assert records[0].source_format == "ris"
        assert records[1].title == "Transformer Architecture"

    def test_import_empty_ris(self, empty_ris):
        imp = RISImporter()
        records = imp.import_file(empty_ris)
        assert records == []

    def test_import_no_title_ris(self, no_title_ris):
        imp = RISImporter()
        records = imp.import_file(no_title_ris)
        assert records == []

    def test_import_nonexistent_file(self):
        imp = RISImporter()
        records = imp.import_file(Path("nonexistent.ris"))
        assert records == []

    def test_format_name(self):
        assert RISImporter().format_name == "RIS"

    def test_ris_read_failure(self, ris_file):
        imp = RISImporter()
        with patch("smartlit.importers.rispy") as mock_rispy:
            mock_rispy.read.side_effect = Exception("parse error")
            records = imp.import_file(ris_file)
            assert records == []


# --- BibTeXImporter Tests ---

class TestBibTeXImporter:
    def test_can_import_bibtex(self):
        imp = BibTeXImporter()
        assert imp.can_import(Path("test.bib"))
        assert imp.can_import(Path("test.bibtex"))
        assert not imp.can_import(Path("test.ris"))

    def test_import_bibtex(self, bib_file):
        imp = BibTeXImporter()
        records = imp.import_file(bib_file)
        assert len(records) == 2
        assert records[0].title == "Deep Learning for NLP"
        assert records[0].authors == ["Smith, John", "Doe, Jane"]
        assert records[0].year == "2024"
        assert records[0].source_format == "bibtex"

    def test_import_nonexistent_bibtex(self):
        imp = BibTeXImporter()
        records = imp.import_file(Path("nonexistent.bib"))
        assert records == []

    def test_format_name(self):
        assert BibTeXImporter().format_name == "BibTeX"


# --- EndNoteXMLImporter Tests ---

class TestEndNoteXMLImporter:
    def test_can_import_xml(self, xml_file):
        imp = EndNoteXMLImporter()
        assert imp.can_import(xml_file)
        assert not imp.can_import(Path("test.ris"))

    def test_import_xml(self, xml_file):
        imp = EndNoteXMLImporter()
        records = imp.import_file(xml_file)
        assert len(records) == 1
        assert records[0].title == "Deep Learning for NLP"
        assert records[0].authors == ["Smith, John", "Doe, Jane"]
        assert records[0].year == "2024"
        assert records[0].source_format == "endnote_xml"

    def test_import_nonexistent_xml(self):
        imp = EndNoteXMLImporter()
        records = imp.import_file(Path("nonexistent.xml"))
        assert records == []

    def test_generic_xml_import(self, tmp_dir):
        content = '<?xml version="1.0"?>\n<root>\n<entry><title>Test</title><author>A;B</author><year>2020</year></entry>\n</root>'
        p = tmp_dir / "generic.xml"
        p.write_text(content, encoding="utf-8")
        imp = EndNoteXMLImporter()
        records = imp.import_file(p)
        assert len(records) == 1
        assert records[0].title == "Test"

    def test_format_name(self):
        assert EndNoteXMLImporter().format_name == "EndNote XML"


# --- CSVImporter Tests ---

class TestCSVImporter:
    def test_can_import_csv(self):
        imp = CSVImporter()
        assert imp.can_import(Path("test.csv"))
        assert not imp.can_import(Path("test.ris"))

    def test_import_csv(self, csv_file):
        imp = CSVImporter()
        records = imp.import_file(csv_file)
        assert len(records) == 2
        assert records[0].title == "Deep Learning for NLP"
        assert records[0].authors == ["Smith, John", "Doe, Jane"]
        assert records[0].year == "2024"
        assert records[0].keywords == ["deep learning", "NLP"]
        assert records[0].source_format == "csv"

    def test_import_nonexistent_csv(self):
        imp = CSVImporter()
        records = imp.import_file(Path("nonexistent.csv"))
        assert records == []

    def test_import_csv_no_title(self, tmp_dir):
        p = tmp_dir / "notitle.csv"
        with open(p, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Year", "Author"])
            writer.writerow(["2024", "Smith"])
        imp = CSVImporter()
        records = imp.import_file(p)
        assert records == []

    def test_format_name(self):
        assert CSVImporter().format_name == "CSV"


# --- ImportedRecord Tests ---

class TestImportedRecord:
    def test_to_dict(self):
        rec = ImportedRecord(
            title="Test", authors=["A"], year="2024",
            doi="10.1234/test", keywords=["kw1"],
            source_format="ris",
        )
        d = rec.to_dict()
        assert d["title"] == "Test"
        assert d["authors"] == ["A"]
        assert d["source_format"] == "ris"

    def test_defaults(self):
        rec = ImportedRecord()
        assert rec.title == ""
        assert rec.authors == []
        assert rec.year is None


# --- Registry and convenience function tests ---

class TestRegistry:
    def test_get_importer_ris(self):
        imp = get_importer(Path("test.ris"))
        assert isinstance(imp, RISImporter)

    def test_get_importer_bib(self):
        imp = get_importer(Path("test.bib"))
        assert isinstance(imp, BibTeXImporter)

    def test_get_importer_csv(self):
        imp = get_importer(Path("test.csv"))
        assert isinstance(imp, CSVImporter)

    def test_get_importer_unknown(self):
        imp = get_importer(Path("test.xyz"))
        assert imp is None

    def test_import_file_convenience(self, ris_file):
        records = import_file(ris_file)
        assert len(records) == 2

    def test_import_file_unknown(self, tmp_dir):
        p = tmp_dir / "test.xyz"
        p.write_text("data")
        records = import_file(p)
        assert records == []
