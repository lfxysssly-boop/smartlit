"""General-purpose importers for SmartLit (Phase 2.2 T2.5+T2.6).

Supports RIS, BibTeX, EndNote tagged text/XML, and CSV import formats.
"""
from __future__ import annotations

import csv
import re
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.importers")

try:
    import rispy
    HAS_RISPY = True
except ImportError:
    rispy = None  # type: ignore[assignment]
    HAS_RISPY = False

try:
    import bibtexparser
    HAS_BIBTEXPARSER = True
except ImportError:
    bibtexparser = None  # type: ignore[assignment]
    HAS_BIBTEXPARSER = False

try:
    import xml.etree.ElementTree as ET
    HAS_XML = True
except ImportError:
    ET = None  # type: ignore[assignment]
    HAS_XML = False


@dataclass
class ImportedRecord:
    """A single literature record imported from an external format."""
    title: str = ""
    authors: list[str] = field(default_factory=list)
    year: str | None = None
    doi: str | None = None
    abstract: str | None = None
    keywords: list[str] = field(default_factory=list)
    journal: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    publisher: str | None = None
    isbn: str | None = None
    url: str | None = None
    record_type: str = "article"
    source_format: str = ""
    raw_data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title, "authors": self.authors, "year": self.year,
            "doi": self.doi, "abstract": self.abstract, "keywords": self.keywords,
            "journal": self.journal, "volume": self.volume, "issue": self.issue,
            "pages": self.pages, "publisher": self.publisher, "isbn": self.isbn,
            "url": self.url, "record_type": self.record_type,
            "source_format": self.source_format,
        }


class BaseImporter(ABC):
    """Abstract base for all importers."""
    @abstractmethod
    def can_import(self, file_path: Path) -> bool: ...
    @abstractmethod
    def import_file(self, file_path: Path) -> list[ImportedRecord]: ...
    @property
    @abstractmethod
    def format_name(self) -> str: ...


def reference_text_encoding(path: Path) -> str:
    """Decode common UTF-8/UTF-16 bibliography exports without guessing ANSI."""
    with path.open("rb") as source:
        prefix = source.read(2)
    return "utf-16" if prefix in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"


class RISImporter(BaseImporter):
    """Import RIS files and EndNote tagged text exported with an ENW extension."""
    SUPPORTED_EXTENSIONS: set[str] = {".ris", ".enw"}

    def can_import(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in self.SUPPORTED_EXTENSIONS

    def import_file(self, file_path: Path) -> list[ImportedRecord]:
        file_path = Path(file_path)
        if not file_path.is_file():
            logger.error("Reference file not found: %s", file_path)
            return []
        try:
            with file_path.open(encoding=reference_text_encoding(file_path)) as source:
                if file_path.suffix.lower() == ".enw":
                    first = next((line for line in source if line.strip()), "")
                    source.seek(0)
                    if first.startswith("%"):
                        records = self._parse_endnote_tagged(source)
                        logger.info("Imported %d tagged EndNote records: %s", len(records), file_path)
                        return records
                # Some sources distribute ordinary RIS under the .enw name.
                if not HAS_RISPY:
                    logger.error("rispy not installed for RIS import")
                    return []
                entries = rispy.load(source)
            records = []
            for entry in entries:
                record = self._parse_ris_entry(entry)
                if record:
                    records.append(record)
            logger.info("Imported %d records from RIS: %s", len(records), file_path)
            return records
        except Exception:
            logger.exception("Failed to import references: %s", file_path)
            return []

    @staticmethod
    def _parse_endnote_tagged(source: Iterable[str]) -> list[ImportedRecord]:
        records: list[ImportedRecord] = []
        fields: dict[str, list[str]] = {}
        last: str | None = None

        def first(tag: str) -> str | None:
            return next((value for value in fields.get(tag, ()) if value), None)

        def finish() -> None:
            title = first("T")
            if title:
                kind = (first("0") or "article").lower()
                journal = first("J")
                if not journal and kind in {"journal article", "electronic article"}:
                    journal = first("B")
                records.append(ImportedRecord(
                    title=title, authors=[value for value in fields.get("A", ()) if value],
                    year=first("D"), doi=first("R"), abstract=first("X"),
                    keywords=[value for value in fields.get("K", ()) if value],
                    journal=journal, volume=first("V"), issue=first("N"), pages=first("P"),
                    publisher=first("I"), isbn=first("@") if "book" in kind else None,
                    url=first("U"), record_type=kind, source_format="endnote_tagged",
                ))
            fields.clear()

        for raw in source:
            line = raw.rstrip()
            if not line:
                finish()
                last = None
                continue
            match = re.fullmatch(r"%(\S)(?:[ \t]+(.*))?", line)
            if match:
                tag, value = match.groups()
                if tag == "0" and fields:
                    finish()
                fields.setdefault(tag, []).append(value or "")
                last = tag
            elif last is not None and not line.startswith("%"):
                fields[last][-1] = (fields[last][-1] + "\n" + line.strip()).lstrip("\n")
        finish()
        return records

    def _parse_ris_entry(self, entry: dict[str, Any]) -> ImportedRecord | None:
        # rispy converts RIS tags to lowercase descriptive keys
        title = entry.get("title", "")
        if not title:
            return None
        authors = entry.get("authors", [])
        if isinstance(authors, str):
            authors = [authors]
        keywords = entry.get("keywords", [])
        if isinstance(keywords, str):
            keywords = [keywords]
        return ImportedRecord(
            title=title.strip(), authors=authors,
            year=str(entry.get("year", "")) or None,
            doi=entry.get("doi", "") or None,
            abstract=entry.get("abstract", "") or None,
            keywords=keywords,
            journal=entry.get("journal_name", entry.get("secondary_title", "")) or None,
            volume=entry.get("volume", "") or None,
            issue=entry.get("number", "") or None,
            pages=entry.get("start_page", "") or None,
            publisher=entry.get("publisher", "") or None,
            url=entry.get("url", "") or None,
            record_type=entry.get("type_of_reference", "JOUR").lower(),
            source_format="ris",
            raw_data={k: str(v) for k, v in entry.items()},
        )

    @staticmethod
    def _first(entry: dict[str, Any], *keys: str) -> str:
        for key in keys:
            val = entry.get(key, "")
            if val:
                return val if isinstance(val, str) else str(val)
        return ""

    @property
    def format_name(self) -> str:
        return "RIS"


class BibTeXImporter(BaseImporter):
    """Import BibTeX format files."""
    SUPPORTED_EXTENSIONS: set[str] = {".bib", ".bibtex"}

    def can_import(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in self.SUPPORTED_EXTENSIONS

    def import_file(self, file_path: Path) -> list[ImportedRecord]:
        file_path = Path(file_path)
        if not file_path.exists():
            logger.error("BibTeX file not found: %s", file_path)
            return []
        if not HAS_BIBTEXPARSER:
            logger.error("bibtexparser not installed")
            return []
        try:
            with open(file_path, encoding="utf-8") as f:
                bib_db = bibtexparser.load(f)
            records = []
            for entry in bib_db.entries:
                record = self._parse_bibtex_entry(entry)
                if record:
                    records.append(record)
            logger.info("Imported %d records from BibTeX: %s", len(records), file_path)
            return records
        except Exception:
            logger.exception("Failed to import BibTeX: %s", file_path)
            return []

    def _parse_bibtex_entry(self, entry: dict[str, str]) -> ImportedRecord | None:
        title = entry.get("title", "")
        if not title:
            return None
        authors_raw = entry.get("author", "")
        authors = [a.strip() for a in authors_raw.split(" and ")] if authors_raw else []
        keywords_raw = entry.get("keywords", "")
        keywords = [k.strip() for k in keywords_raw.split(",")] if keywords_raw else []
        return ImportedRecord(
            title=title.strip().replace("{", "").replace("}", ""),
            authors=authors, year=entry.get("year", "") or None,
            doi=entry.get("doi", "") or None, abstract=entry.get("abstract", "") or None,
            keywords=keywords, journal=entry.get("journal", "") or None,
            volume=entry.get("volume", "") or None, issue=entry.get("number", "") or None,
            pages=entry.get("pages", "") or None, publisher=entry.get("publisher", "") or None,
            isbn=entry.get("isbn", "") or None,
            url=entry.get("url", entry.get("link", "")) or None,
            record_type=entry.get("ENTRYTYPE", "article").lower(),
            source_format="bibtex", raw_data=dict(entry),
        )

    @property
    def format_name(self) -> str:
        return "BibTeX"


class EndNoteXMLImporter(BaseImporter):
    """Import EndNote XML format files."""
    SUPPORTED_EXTENSIONS: set[str] = {".xml"}

    def can_import(self, file_path: Path) -> bool:
        if file_path.suffix.lower() != ".xml":
            return False
        try:
            with open(file_path, encoding="utf-8", errors="replace") as f:
                head = f.read(500)
            return "<records>" in head or "<xml" in head.lower()
        except Exception:
            return False

    def import_file(self, file_path: Path) -> list[ImportedRecord]:
        file_path = Path(file_path)
        if not file_path.exists():
            logger.error("XML file not found: %s", file_path)
            return []
        if not HAS_XML:
            return []
        try:
            tree = ET.parse(str(file_path))
            root = tree.getroot()
            records = []
            for rec_elem in root.iter("record"):
                record = self._parse_endnote_record(rec_elem)
                if record:
                    records.append(record)
            if not records:
                for tag in ("entry", "item", "article", "reference"):
                    for elem in root.iter(tag):
                        record = self._parse_generic_xml(elem)
                        if record:
                            records.append(record)
                    if records:
                        break
            logger.info("Imported %d records from XML: %s", len(records), file_path)
            return records
        except ET.ParseError:
            logger.error("Invalid XML: %s", file_path)
            return []
        except Exception:
            logger.exception("Failed to import XML: %s", file_path)
            return []

    def _parse_endnote_record(self, elem: Any) -> ImportedRecord | None:
        title = ""
        authors: list[str] = []
        year = doi = abstract = journal = volume = issue = pages = None
        keywords: list[str] = []
        for contrib in elem.iter("contributor"):
            for auth in contrib.iter("author"):
                name = (auth.text or "").strip()
                if name:
                    authors.append(name)
        for titles in elem.iter("titles"):
            for t in titles.iter("title"):
                title = (t.text or "").strip()
                break
        for dates in elem.iter("dates"):
            for y in dates.iter("year"):
                year = (y.text or "").strip() or None
        for d in elem.iter("doi"):
            doi = (d.text or "").strip() or None
        for a in elem.iter("abstract"):
            abstract = (a.text or "").strip() or None
        for kw in elem.iter("keyword"):
            k = (kw.text or "").strip()
            if k:
                keywords.append(k)
        for v in elem.iter("volume"):
            volume = (v.text or "").strip() or None
        for i in elem.iter("issue"):
            issue = (i.text or "").strip() or None
        for p in elem.iter("pages"):
            pages = (p.text or "").strip() or None
        for j in elem.iter("periodical"):
            for ft in j.iter("full-title"):
                journal = (ft.text or "").strip() or None
                break
        if not title:
            return None
        return ImportedRecord(
            title=title, authors=authors, year=year, doi=doi,
            abstract=abstract, keywords=keywords, journal=journal,
            volume=volume, issue=issue, pages=pages, source_format="endnote_xml",
        )

    def _parse_generic_xml(self, elem: Any) -> ImportedRecord | None:
        def _text(tag: str) -> str | None:
            child = elem.find(tag)
            return (child.text or "").strip() if child is not None and child.text else None
        title = _text("title")
        if not title:
            return None
        authors_raw = _text("authors") or _text("author") or ""
        authors = [a.strip() for a in authors_raw.split(";")] if authors_raw else []
        kw_raw = _text("keywords") or ""
        keywords = [k.strip() for k in kw_raw.split(",")] if kw_raw else []
        return ImportedRecord(
            title=title, authors=authors,
            year=_text("year") or _text("date"), doi=_text("doi"),
            abstract=_text("abstract") or _text("summary"), keywords=keywords,
            journal=_text("journal") or _text("source"), volume=_text("volume"),
            issue=_text("issue") or _text("number"), pages=_text("pages"),
            source_format="generic_xml",
        )

    @property
    def format_name(self) -> str:
        return "EndNote XML"


class CSVImporter(BaseImporter):
    """Import CSV format files."""
    SUPPORTED_EXTENSIONS: set[str] = {".csv"}
    COLUMN_MAP: dict[str, list[str]] = {
        "title": ["title", "ti", "t1", "name"],
        "authors": ["authors", "author", "au", "a1", "creator"],
        "year": ["year", "py", "date", "y1", "publication_year"],
        "doi": ["doi", "do"],
        "abstract": ["abstract", "ab", "n2", "summary", "description"],
        "keywords": ["keywords", "kw", "tags"],
        "journal": ["journal", "jo", "ja", "source", "publication"],
        "volume": ["volume", "vl"],
        "issue": ["issue", "is", "number"],
        "pages": ["pages", "sp"],
        "publisher": ["publisher", "pb"],
        "url": ["url", "ur", "link"],
    }

    def can_import(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in self.SUPPORTED_EXTENSIONS

    def import_file(self, file_path: Path) -> list[ImportedRecord]:
        file_path = Path(file_path)
        if not file_path.exists():
            logger.error("CSV file not found: %s", file_path)
            return []
        try:
            records = []
            with open(file_path, encoding="utf-8-sig", newline="") as f:
                sample = f.read(4096)
                f.seek(0)
                sniffer = csv.Sniffer()
                try:
                    dialect = sniffer.sniff(sample)
                except csv.Error:
                    dialect = csv.excel
                reader = csv.DictReader(f, dialect=dialect)
                field_map = self._build_field_map(reader.fieldnames or [])
                for row in reader:
                    record = self._parse_csv_row(row, field_map)
                    if record:
                        records.append(record)
            logger.info("Imported %d records from CSV: %s", len(records), file_path)
            return records
        except Exception:
            logger.exception("Failed to import CSV: %s", file_path)
            return []

    def _build_field_map(self, fieldnames: list[str]) -> dict[str, str]:
        result: dict[str, str] = {}
        lower_names = {name.lower().strip(): name for name in fieldnames}
        for canonical, aliases in self.COLUMN_MAP.items():
            for alias in aliases:
                if alias in lower_names:
                    result[canonical] = lower_names[alias]
                    break
        return result

    def _parse_csv_row(self, row: dict[str, str], field_map: dict[str, str]) -> ImportedRecord | None:
        def _get(key: str) -> str:
            col = field_map.get(key, "")
            return row.get(col, "").strip() if col else ""
        title = _get("title")
        if not title:
            return None
        authors_raw = _get("authors")
        authors = [a.strip() for a in authors_raw.split(";")] if authors_raw else []
        if not authors and authors_raw:
            authors = [a.strip() for a in authors_raw.split(",")]
        kw_raw = _get("keywords")
        sep = ";" if ";" in kw_raw else ","
        keywords = [k.strip() for k in kw_raw.split(sep)] if kw_raw else []
        return ImportedRecord(
            title=title, authors=authors,
            year=_get("year") or None, doi=_get("doi") or None,
            abstract=_get("abstract") or None, keywords=keywords,
            journal=_get("journal") or None, volume=_get("volume") or None,
            issue=_get("issue") or None, pages=_get("pages") or None,
            publisher=_get("publisher") or None, url=_get("url") or None,
            source_format="csv",
        )

    @property
    def format_name(self) -> str:
        return "CSV"


IMPORTERS: list[BaseImporter] = [
    RISImporter(), BibTeXImporter(), EndNoteXMLImporter(), CSVImporter(),
]


def get_importer(file_path: Path) -> BaseImporter | None:
    for importer in IMPORTERS:
        if importer.can_import(file_path):
            return importer
    return None


def import_file(file_path: Path) -> list[ImportedRecord]:
    importer = get_importer(file_path)
    if importer is None:
        logger.warning("No importer found for: %s", file_path)
        return []
    return importer.import_file(file_path)
