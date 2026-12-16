"""Batch export and reporting for SmartLit."""

import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from smartlit.db import Database
from smartlit.models import LiteratureRecord, ProcessingStatus


def _make_cite_key(record: LiteratureRecord) -> str:
    """Generate a BibTeX cite key from authors, year, and title."""
    first_author = "unknown"
    if record.authors:
        # Use last name (last word) of first author, lowercased
        first_author = record.authors[0].split()[-1].lower() if record.authors[0] else "unknown"
    year = record.year or 0
    # Use first meaningful word from title, lowercased
    title_word = "untitled"
    if record.title:
        words = re.findall(r"[a-zA-Z]+", record.title)
        # Skip common stop words
        stop_words = {"a", "an", "the", "of", "in", "on", "for", "and", "or", "to", "with", "by"}
        for w in words:
            if w.lower() not in stop_words:
                title_word = w.lower()
                break
    # Sanitize: only alphanumeric
    first_author = re.sub(r"[^a-z0-9]", "", first_author)
    title_word = re.sub(r"[^a-z0-9]", "", title_word)
    return f"{first_author}{year}{title_word}"


class Exporter:
    """Batch exporter for literature records."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def export_bibtex(self, output_path: str | Path) -> int:
        """Export records to BibTeX format. Returns number of records exported."""
        records = self._db.get_all_records()
        output_path = Path(output_path)
        lines: list[str] = []
        base_keys = [_make_cite_key(record) for record in records]
        counts = Counter(base_keys)
        reserved = set(base_keys)
        for rec, base_key in zip(records, base_keys):
            key = base_key
            if counts[base_key] > 1:
                # Keep old non-conflicting keys, and distinguish multilingual/same-title collisions.
                digest = hashlib.sha256(rec.file_id.encode("utf-8")).hexdigest()[:12]
                key = f"{base_key}-{digest}"
                counter = 1
                while key in reserved:
                    key = f"{base_key}-{digest}-{counter}"
                    counter += 1
                reserved.add(key)
            title = rec.title or ""
            author_str = " and ".join(rec.authors) if rec.authors else ""
            year = rec.year or ""
            doi = rec.doi or ""
            lines.append(f"@article{{{key},")
            lines.append(f"  title = {{{title}}},")
            lines.append(f"  author = {{{author_str}}},")
            lines.append(f"  year = {{{year}}},")
            lines.append(f"  doi = {{{doi}}},")
            kw_parts = list(rec.research_tags) if rec.research_tags else []
            keywords_str = ", ".join(kw_parts)
            lines.append(f"  keywords = {{{keywords_str}}},")
            comment_parts = []
            if rec.quality_score is not None:
                comment_parts.append(f"quality_score={rec.quality_score}")
            comment_parts.append(f"needs_review={'true' if rec.needs_review else 'false'}")
            comment_str = "; ".join(comment_parts)
            lines.append(f"  comment = {{{comment_str}}}")
            lines.append("}")
            lines.append("")
        output_path.write_text("\n".join(lines), encoding="utf-8")
        return len(records)

    def export_ris(self, output_path: str | Path) -> int:
        """Export records to RIS format. Returns number of records exported."""
        records = self._db.get_all_records()
        output_path = Path(output_path)
        lines: list[str] = []
        for rec in records:
            lines.append("TY  - JOUR")
            if rec.title:
                lines.append(f"TI  - {rec.title}")
            for author in rec.authors:
                lines.append(f"AU  - {author}")
            if rec.year:
                lines.append(f"PY  - {rec.year}")
            if rec.doi:
                lines.append(f"DO  - {rec.doi}")
            if rec.quality_score is not None or rec.needs_review:
                note_parts = []
                if rec.quality_score is not None:
                    note_parts.append(f"quality_score={rec.quality_score}")
                note_parts.append(f"needs_review={'true' if rec.needs_review else 'false'}")
                lines.append(f"N1  - {'; '.join(note_parts)}")
            for tag in rec.research_tags:
                lines.append(f"KW  - {tag}")
            lines.append("ER  - ")
            lines.append("")
        output_path.write_text("\n".join(lines), encoding="utf-8")
        return len(records)

    def export_csv(self, output_path: str | Path) -> int:
        """Export records to CSV. Returns number of records exported."""
        records = self._db.get_all_records()
        output_path = Path(output_path)
        with output_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["file_id", "title", "authors", "year", "doi", "keywords", "status", "relevance_score", "research_tags", "quality_score", "needs_review"])
            for rec in records:
                writer.writerow([
                    rec.file_id,
                    rec.title or "",
                    "; ".join(rec.authors) if rec.authors else "",
                    rec.year or "",
                    rec.doi or "",
                    "",  # keywords not on LiteratureRecord
                    rec.status.value,
                    "",  # relevance_score not on LiteratureRecord
                    "; ".join(rec.research_tags) if rec.research_tags else "",
                    rec.quality_score if rec.quality_score is not None else "",
                    rec.needs_review,
                ])
        return len(records)

    def export_json(self, output_path: str | Path) -> int:
        """Export records to JSON. Returns number of records exported."""
        records = self._db.get_all_records()
        output_path = Path(output_path)
        data = []
        for rec in records:
            data.append({
                "file_id": rec.file_id,
                "title": rec.title,
                "authors": rec.authors,
                "year": rec.year,
                "doi": rec.doi,
                "status": rec.status.value,
                "research_tags": rec.research_tags,
                "quality_score": rec.quality_score,
                "needs_review": rec.needs_review,
            })
        output_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return len(records)

    def generate_report(self, output_path: str | Path) -> str:
        """Generate a Markdown report. Returns the report content."""
        output_path = Path(output_path)
        counts = self._db.get_status_counts()
        total = sum(counts.values())
        records = self._db.get_all_records()
        today = datetime.now().strftime("%Y-%m-%d")

        lines = [
            "# SmartLit Processing Report",
            f"Generated: {today}",
            "",
            "## Statistics",
            "| Status | Count |",
            "|--------|-------|",
        ]
        for status_val in ProcessingStatus:
            cnt = counts.get(status_val.value, 0)
            if cnt > 0 or status_val in (ProcessingStatus.COMPLETED, ProcessingStatus.FAILED, ProcessingStatus.PENDING):
                lines.append(f"| {status_val.value} | {cnt} |")
        lines.append(f"| **total** | **{total}** |")
        lines.append("")
        lines.append("## Recent Records")
        for rec in records[:20]:
            author_year = ""
            if rec.authors and rec.year:
                author_year = f" ({rec.authors[0]}, {rec.year})"
            elif rec.year:
                author_year = f" ({rec.year})"
            elif rec.authors:
                author_year = f" ({rec.authors[0]})"
            title = rec.title or "Untitled"
            lines.append(f"- [{title}]{author_year}")
        content = "\n".join(lines)
        output_path.write_text(content, encoding="utf-8")
        return content
