"""Tests for structured_output.py (Phase 3 T3.4)."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, mock_open, patch

import pytest

from smartlit.structured_output import (
    EquationBlock,
    ImageBlock,
    MarkdownTableParser,
    MinerULayoutParser,
    PageLayout,
    StructuredDocument,
    TableBlock,
    TextBlock,
    _parse_html_table,
    _parse_html_table_regex,
)


# =====================================================================
# TextBlock
# =====================================================================

class TestTextBlock:
    def test_creation(self):
        tb = TextBlock(text="Hello", is_header=False)
        assert tb.text == "Hello"
        assert tb.bbox is None
        assert tb.font_size is None
        assert tb.is_header is False

    def test_with_bbox(self):
        tb = TextBlock(text="Title", bbox=(10.0, 20.0, 100.0, 30.0), is_header=True, font_size=14.0)
        assert tb.bbox == (10.0, 20.0, 100.0, 30.0)
        assert tb.is_header is True
        assert tb.font_size == 14.0


# =====================================================================
# TableBlock
# =====================================================================

class TestTableBlock:
    def test_creation(self):
        t = TableBlock(headers=["A", "B"], rows=[["1", "2"], ["3", "4"]])
        assert t.headers == ["A", "B"]
        assert len(t.rows) == 2

    def test_to_markdown(self):
        t = TableBlock(headers=["Name", "Age"], rows=[["Alice", "30"], ["Bob", "25"]])
        md = t.to_markdown()
        assert "| Name | Age |" in md
        assert "| --- | --- |" in md
        assert "| Alice | 30 |" in md
        assert "| Bob | 25 |" in md

    def test_to_markdown_empty(self):
        t = TableBlock(headers=[], rows=[])
        assert t.to_markdown() == ""

    def test_to_markdown_mismatched_rows(self):
        t = TableBlock(headers=["A", "B", "C"], rows=[["1", "2"]])
        md = t.to_markdown()
        assert "| A | B | C |" in md
        # Padded with empty string
        assert "| 1 | 2 |  |" in md


# =====================================================================
# ImageBlock / EquationBlock
# =====================================================================

class TestImageBlock:
    def test_creation(self):
        img = ImageBlock(path="/tmp/img.png")
        assert img.path == "/tmp/img.png"
        assert img.bbox is None
        assert img.description is None


class TestEquationBlock:
    def test_creation(self):
        eq = EquationBlock(latex="E = mc^2")
        assert eq.latex == "E = mc^2"
        assert eq.bbox is None


# =====================================================================
# PageLayout / StructuredDocument
# =====================================================================

class TestPageLayout:
    def test_creation(self):
        pl = PageLayout(page_number=1)
        assert pl.page_number == 1
        assert pl.text_blocks == []
        assert pl.tables == []
        assert pl.images == []
        assert pl.equations == []


class TestStructuredDocument:
    def test_creation(self):
        doc = StructuredDocument()
        assert doc.pages == []
        assert doc.metadata == {}
        assert doc.full_text == ""

    def test_to_dict(self):
        doc = StructuredDocument(
            pages=[PageLayout(page_number=1, text_blocks=[TextBlock(text="Hello")])],
            metadata={"source": "test"},
            full_text="Hello",
        )
        d = doc.to_dict()
        assert d["metadata"]["source"] == "test"
        assert d["full_text"] == "Hello"
        assert len(d["pages"]) == 1
        assert d["pages"][0]["text_blocks"][0]["text"] == "Hello"

    def test_to_json(self):
        doc = StructuredDocument(
            pages=[PageLayout(page_number=1, tables=[TableBlock(headers=["A"], rows=[["1"]])])],
            full_text="",
        )
        j = doc.to_json()
        parsed = json.loads(j)
        assert parsed["pages"][0]["tables"][0]["headers"] == ["A"]

    def test_to_dict_with_bbox(self):
        doc = StructuredDocument(
            pages=[PageLayout(
                page_number=1,
                text_blocks=[TextBlock(text="X", bbox=(1.0, 2.0, 3.0, 4.0))],
            )],
        )
        d = doc.to_dict()
        assert d["pages"][0]["text_blocks"][0]["bbox"] == [1.0, 2.0, 3.0, 4.0]


# =====================================================================
# MarkdownTableParser
# =====================================================================

class TestMarkdownTableParser:
    def test_parse_single_table(self):
        md = """Some text

| Name | Age |
| --- | --- |
| Alice | 30 |
| Bob | 25 |

More text"""
        parser = MarkdownTableParser()
        tables = parser.parse_tables(md)
        assert len(tables) == 1
        assert tables[0].headers == ["Name", "Age"]
        assert tables[0].rows == [["Alice", "30"], ["Bob", "25"]]

    def test_parse_multiple_tables(self):
        md = """| A | B |
| --- | --- |
| 1 | 2 |

Some text

| C | D |
| --- | --- |
| 3 | 4 |"""
        parser = MarkdownTableParser()
        tables = parser.parse_tables(md)
        assert len(tables) == 2
        assert tables[0].headers == ["A", "B"]
        assert tables[1].headers == ["C", "D"]

    def test_parse_no_tables(self):
        parser = MarkdownTableParser()
        assert parser.parse_tables("Just plain text") == []
        assert parser.parse_tables("") == []

    def test_is_separator_row(self):
        parser = MarkdownTableParser()
        assert parser._is_separator_row("| --- | --- |")
        assert parser._is_separator_row("|:---:|:---|")
        assert not parser._is_separator_row("| Name | Age |")

    def test_parse_cells(self):
        parser = MarkdownTableParser()
        assert parser._parse_cells("| A | B | C |") == ["A", "B", "C"]
        assert parser._parse_cells("| single |") == ["single"]


# =====================================================================
# HTML table parsing
# =====================================================================

class TestHTMLTableParsing:
    def test_parse_html_table_regex(self):
        html = """<table>
        <tr><th>Name</th><th>Age</th></tr>
        <tr><td>Alice</td><td>30</td></tr>
        <tr><td>Bob</td><td>25</td></tr>
        </table>"""
        table = _parse_html_table_regex(html)
        assert table is not None
        assert table.headers == ["Name", "Age"]
        assert table.rows == [["Alice", "30"], ["Bob", "25"]]

    def test_parse_html_table_regex_empty(self):
        assert _parse_html_table_regex("") is None
        assert _parse_html_table_regex("<div>no table</div>") is None


# =====================================================================
# MinerULayoutParser
# =====================================================================

class TestMinerULayoutParser:
    def test_parse_nonexistent_file(self):
        parser = MinerULayoutParser()
        result = parser.parse(Path("nonexistent.json"))
        assert result.pages == []

    def test_parse_valid_middle_json(self, tmp_path):
        data = {
            "pdf_info": [
                {
                    "para_blocks": [
                        {
                            "type": "text",
                            "text": "Introduction",
                            "level": 1,
                            "bbox": [10, 20, 100, 30],
                        },
                        {
                            "type": "text",
                            "text": "This is the body text.",
                            "bbox": [10, 40, 200, 60],
                        },
                    ],
                    "tables": [],
                    "images": [],
                }
            ]
        }
        json_file = tmp_path / "test_middle.json"
        json_file.write_text(json.dumps(data), encoding="utf-8")

        parser = MinerULayoutParser()
        result = parser.parse(json_file)
        assert len(result.pages) == 1
        assert len(result.pages[0].text_blocks) == 2
        assert result.pages[0].text_blocks[0].is_header is True
        assert result.pages[0].text_blocks[0].text == "Introduction"
        assert result.full_text != ""

    def test_parse_table_block(self, tmp_path):
        data = {
            "pdf_info": [
                {
                    "para_blocks": [],
                    "tables": [
                        {
                            "html": "<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>",
                            "bbox": [10, 10, 100, 50],
                        }
                    ],
                    "images": [],
                }
            ]
        }
        json_file = tmp_path / "test_table.json"
        json_file.write_text(json.dumps(data), encoding="utf-8")

        parser = MinerULayoutParser()
        result = parser.parse(json_file)
        assert len(result.pages[0].tables) == 1
        assert result.pages[0].tables[0].headers == ["A", "B"]

    def test_parse_invalid_json(self, tmp_path):
        bad_file = tmp_path / "bad.json"
        bad_file.write_text("not json", encoding="utf-8")

        parser = MinerULayoutParser()
        result = parser.parse(bad_file)
        assert result.pages == []

    def test_parse_image_block(self, tmp_path):
        data = {
            "pdf_info": [
                {
                    "para_blocks": [
                        {
                            "type": "image",
                            "img_path": "/tmp/fig1.png",
                            "bbox": [0, 0, 200, 200],
                        }
                    ],
                    "tables": [],
                    "images": [],
                }
            ]
        }
        json_file = tmp_path / "test_img.json"
        json_file.write_text(json.dumps(data), encoding="utf-8")

        parser = MinerULayoutParser()
        result = parser.parse(json_file)
        assert len(result.pages[0].images) == 1
        assert result.pages[0].images[0].path == "/tmp/fig1.png"

    def test_parse_equation_block(self, tmp_path):
        data = {
            "pdf_info": [
                {
                    "para_blocks": [
                        {
                            "type": "equation",
                            "text": "E = mc^2",
                            "bbox": [10, 10, 50, 20],
                        }
                    ],
                    "tables": [],
                    "images": [],
                }
            ]
        }
        json_file = tmp_path / "test_eq.json"
        json_file.write_text(json.dumps(data), encoding="utf-8")

        parser = MinerULayoutParser()
        result = parser.parse(json_file)
        assert len(result.pages[0].equations) == 1
        assert result.pages[0].equations[0].latex == "E = mc^2"

    def test_multi_page(self, tmp_path):
        data = {
            "pdf_info": [
                {"para_blocks": [{"type": "text", "text": "Page 1"}], "tables": [], "images": []},
                {"para_blocks": [{"type": "text", "text": "Page 2"}], "tables": [], "images": []},
            ]
        }
        json_file = tmp_path / "test_multi.json"
        json_file.write_text(json.dumps(data), encoding="utf-8")

        parser = MinerULayoutParser()
        result = parser.parse(json_file)
        assert len(result.pages) == 2
        assert result.pages[0].page_number == 1
        assert result.pages[1].page_number == 2
