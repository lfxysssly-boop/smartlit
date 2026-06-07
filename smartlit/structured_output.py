"""Structured output module for SmartLit Phase 3.

Defines data models for structured document representation (text blocks,
tables, images, equations, page layouts) and provides conversion utilities
from MinerU middle.json and MarkItDown Markdown output.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from smartlit.config import StructuredOutputConfig
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.structured_output")


# =====================================================================
# Data models
# =====================================================================

@dataclass
class TextBlock:
    """A block of text with optional bounding box and font info."""

    text: str
    bbox: tuple[float, float, float, float] | None = None
    font_size: float | None = None
    is_header: bool = False


@dataclass
class TableBlock:
    """A structured table with headers and rows."""

    headers: list[str]
    rows: list[list[str]]
    bbox: tuple[float, float, float, float] | None = None

    def to_markdown(self) -> str:
        """Render the table as a Markdown table string."""
        if not self.headers:
            return ""
        lines = ["| " + " | ".join(self.headers) + " |"]
        lines.append("| " + " | ".join("---" for _ in self.headers) + " |")
        for row in self.rows:
            padded = row + [""] * (len(self.headers) - len(row))
            lines.append("| " + " | ".join(padded[:len(self.headers)]) + " |")
        return "\n".join(lines)


@dataclass
class ImageBlock:
    """A reference to an extracted image."""

    path: str
    bbox: tuple[float, float, float, float] | None = None
    description: str | None = None


@dataclass
class EquationBlock:
    """A mathematical equation in LaTeX format."""

    latex: str
    bbox: tuple[float, float, float, float] | None = None


@dataclass
class PageLayout:
    """Structured layout of a single page."""

    page_number: int
    text_blocks: list[TextBlock] = field(default_factory=list)
    tables: list[TableBlock] = field(default_factory=list)
    images: list[ImageBlock] = field(default_factory=list)
    equations: list[EquationBlock] = field(default_factory=list)


@dataclass
class StructuredDocument:
    """Full structured representation of a parsed document."""

    pages: list[PageLayout] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    full_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict (JSON-safe)."""
        return {
            "metadata": self.metadata,
            "full_text": self.full_text,
            "pages": [
                {
                    "page_number": p.page_number,
                    "text_blocks": [
                        {
                            "text": tb.text,
                            "bbox": list(tb.bbox) if tb.bbox else None,
                            "font_size": tb.font_size,
                            "is_header": tb.is_header,
                        }
                        for tb in p.text_blocks
                    ],
                    "tables": [
                        {
                            "headers": t.headers,
                            "rows": t.rows,
                            "bbox": list(t.bbox) if t.bbox else None,
                        }
                        for t in p.tables
                    ],
                    "images": [
                        {
                            "path": img.path,
                            "bbox": list(img.bbox) if img.bbox else None,
                            "description": img.description,
                        }
                        for img in p.images
                    ],
                    "equations": [
                        {
                            "latex": eq.latex,
                            "bbox": list(eq.bbox) if eq.bbox else None,
                        }
                        for eq in p.equations
                    ],
                }
                for p in self.pages
            ],
        }

    def to_json(self, indent: int = 2) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


# =====================================================================
# Configuration
# =====================================================================

# =====================================================================
# Parsers: extract structured data from various sources
# =====================================================================

class MinerULayoutParser:
    """Parse MinerU *_middle.json into StructuredDocument."""

    def parse(self, middle_json_path: Path) -> StructuredDocument:
        """Parse a MinerU middle.json file into a StructuredDocument."""
        middle_json_path = Path(middle_json_path)
        if not middle_json_path.exists():
            logger.warning("Middle JSON not found: %s", middle_json_path)
            return StructuredDocument()

        try:
            with open(middle_json_path, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            logger.exception("Failed to read middle JSON: %s", middle_json_path)
            return StructuredDocument()

        return self._parse_data(data)

    def _parse_data(self, data: dict[str, Any]) -> StructuredDocument:
        pages: list[PageLayout] = []
        full_text_parts: list[str] = []

        pdf_info = data.get("pdf_info", [])
        for page_idx, page_info in enumerate(pdf_info):
            page = self._parse_page(page_idx, page_info)
            pages.append(page)
            page_text = " ".join(tb.text for tb in page.text_blocks)
            full_text_parts.append(page_text)

        return StructuredDocument(
            pages=pages,
            metadata={"source": "mineru_middle", "page_count": len(pages)},
            full_text="\n\n".join(full_text_parts),
        )

    def _parse_page(self, page_idx: int, page_info: dict[str, Any]) -> PageLayout:
        text_blocks: list[TextBlock] = []
        tables: list[TableBlock] = []
        images: list[ImageBlock] = []
        equations: list[EquationBlock] = []

        para_blocks = page_info.get("para_blocks", [])
        for block in para_blocks:
            block_type = block.get("type", "")
            bbox = self._extract_bbox(block)

            if block_type == "text":
                text_content = self._extract_text(block)
                if text_content.strip():
                    font_size = block.get("font_size")
                    is_header = block.get("level", 0) > 0
                    text_blocks.append(TextBlock(
                        text=text_content,
                        bbox=bbox,
                        font_size=font_size,
                        is_header=is_header,
                    ))
            elif block_type == "table":
                table = self._parse_table_block(block, bbox)
                if table:
                    tables.append(table)
            elif block_type == "image":
                img_path = block.get("img_path", "")
                if img_path:
                    images.append(ImageBlock(path=img_path, bbox=bbox))
            elif block_type in ("equation", "formula"):
                latex = block.get("text", "") or block.get("latex", "")
                if latex.strip():
                    equations.append(EquationBlock(latex=latex, bbox=bbox))

        # Also check top-level tables list (MinerU sometimes stores separately)
        for tbl in page_info.get("tables", []):
            bbox = self._extract_bbox(tbl)
            table = self._parse_table_block(tbl, bbox)
            if table:
                tables.append(table)

        # Top-level images
        for img in page_info.get("images", []):
            bbox = self._extract_bbox(img)
            img_path = img.get("img_path", "")
            if img_path:
                images.append(ImageBlock(path=img_path, bbox=bbox))

        return PageLayout(
            page_number=page_idx + 1,
            text_blocks=text_blocks,
            tables=tables,
            images=images,
            equations=equations,
        )

    @staticmethod
    def _extract_bbox(block: dict[str, Any]) -> tuple[float, float, float, float] | None:
        bbox = block.get("bbox") or block.get("bounding_box")
        if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
            try:
                return tuple(float(v) for v in bbox)  # type: ignore[return-value]
            except (ValueError, TypeError):
                pass
        return None

    @staticmethod
    def _extract_text(block: dict[str, Any]) -> str:
        """Extract text from a MinerU block, handling various formats."""
        if "text" in block:
            return str(block["text"])
        lines = block.get("lines", [])
        if isinstance(lines, list):
            parts = []
            for line in lines:
                if isinstance(line, str):
                    parts.append(line)
                elif isinstance(line, dict):
                    parts.append(line.get("text", ""))
            return " ".join(parts)
        return ""

    @staticmethod
    def _parse_table_block(block: dict[str, Any], bbox: tuple | None) -> TableBlock | None:
        """Parse a table block from MinerU data."""
        # MinerU may store table as HTML or structured data
        html = block.get("html", "")
        if html:
            return _parse_html_table(html, bbox)

        headers = block.get("headers", [])
        rows = block.get("rows", [])
        if headers or rows:
            return TableBlock(headers=headers, rows=rows, bbox=bbox)

        return None


class MarkdownTableParser:
    """Parse Markdown table syntax into TableBlock objects."""

    _TABLE_ROW_RE = re.compile(r"^\|(.+)\|$")

    def parse_tables(self, markdown: str) -> list[TableBlock]:
        """Extract all Markdown tables from a Markdown string."""
        tables: list[TableBlock] = []
        lines = markdown.split("\n")
        i = 0

        while i < len(lines):
            line = lines[i].strip()
            # Look for table start: line with pipes followed by separator
            if self._TABLE_ROW_RE.match(line) and i + 1 < len(lines):
                separator = lines[i + 1].strip()
                if self._is_separator_row(separator):
                    table, consumed = self._parse_table_at(lines, i)
                    if table:
                        tables.append(table)
                        i += consumed
                        continue
            i += 1

        return tables

    def _is_separator_row(self, line: str) -> bool:
        """Check if a line is a Markdown table separator (|---|---|)."""
        stripped = line.strip("|").strip()
        if not stripped:
            return False
        cells = [c.strip() for c in stripped.split("|")]
        return all(re.match(r"^:?-+:?$", c) is not None for c in cells if c.strip())

    def _parse_table_at(self, lines: list[str], start: int) -> tuple[TableBlock | None, int]:
        """Parse a table starting at the given line index."""
        headers = self._parse_cells(lines[start])
        if not headers:
            return None, 1

        # Skip separator row
        idx = start + 2  # header + separator
        rows: list[list[str]] = []

        while idx < len(lines):
            line = lines[idx].strip()
            if not self._TABLE_ROW_RE.match(line):
                break
            rows.append(self._parse_cells(line))
            idx += 1

        return TableBlock(headers=headers, rows=rows), idx - start

    @staticmethod
    def _parse_cells(line: str) -> list[str]:
        """Parse cells from a Markdown table row."""
        stripped = line.strip().strip("|")
        return [cell.strip() for cell in stripped.split("|")]


def _parse_html_table(html: str, bbox: tuple | None = None) -> TableBlock | None:
    """Parse an HTML table string into a TableBlock."""
    try:
        from lxml import etree
    except ImportError:
        # Fallback: regex-based extraction
        return _parse_html_table_regex(html, bbox)

    try:
        tree = etree.HTML(html)
        table_elem = tree.find(".//table")
        if table_elem is None:
            return None

        rows = table_elem.findall(".//tr")
        if not rows:
            return None

        all_rows: list[list[str]] = []
        for tr in rows:
            cells = tr.findall(".//th") + tr.findall(".//td")
            all_rows.append([c.text_content().strip() if hasattr(c, "text_content") else (c.text or "").strip() for c in cells])

        if not all_rows:
            return None

        headers = all_rows[0]
        data_rows = all_rows[1:] if len(all_rows) > 1 else []
        return TableBlock(headers=headers, rows=data_rows, bbox=bbox)
    except Exception:
        logger.debug("lxml HTML table parsing failed, trying regex fallback")
        return _parse_html_table_regex(html, bbox)


def _parse_html_table_regex(html: str, bbox: tuple | None = None) -> TableBlock | None:
    """Regex-based HTML table parser fallback."""
    row_pattern = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL | re.IGNORECASE)
    cell_pattern = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.DOTALL | re.IGNORECASE)

    rows_raw = row_pattern.findall(html)
    if not rows_raw:
        return None

    all_rows: list[list[str]] = []
    for row_html in rows_raw:
        cells = cell_pattern.findall(row_html)
        all_rows.append([re.sub(r"<[^>]+>", "", c).strip() for c in cells])

    if not all_rows:
        return None

    headers = all_rows[0]
    data_rows = all_rows[1:] if len(all_rows) > 1 else []
    return TableBlock(headers=headers, rows=data_rows, bbox=bbox)
