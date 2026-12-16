"""Enhanced Obsidian output with Dataview, Jinja2, Zotero links, update support."""
from __future__ import annotations

import codecs
import json
import os
import re
import stat
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from prompts.extraction_schemas import ExtractedKnowledge
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.obsidian_output")

try:
    from jinja2 import Template as JinjaTemplate
    _HAS_JINJA2 = True
except ImportError:
    _HAS_JINJA2 = False


class ObsidianWriter:
    """Write ExtractedKnowledge as Obsidian-flavoured Markdown notes."""

    def __init__(
        self,
        vault_path: str,
        output_folder: str = "文献笔记",
        link_style: str = "wiki",
        add_frontmatter: bool = True,
        add_source_link: bool = True,
        template_dir: str | None = None,
        update_existing: bool = False,
        generate_author_pages: bool = True,
        generate_topic_pages: bool = True,
        generate_journal_pages: bool = True,
        generate_year_pages: bool = True,
        generate_moc: bool = True,
        author_folder: str = "作者",
        topic_folder: str = "研究方向",
        journal_folder: str = "期刊",
        year_folder: str = "年份",
    ) -> None:
        self.vault_path = Path(vault_path).expanduser()
        self.output_dir = self.vault_path / output_folder
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.link_style = link_style
        self.add_frontmatter = add_frontmatter
        self.add_source_link = add_source_link
        self.template_dir = Path(template_dir) if template_dir else None
        self.update_existing = update_existing
        self._update_lock = threading.Lock()
        # Phase 3 T3.3: Knowledge graph settings
        self.generate_author_pages = generate_author_pages
        self.generate_topic_pages = generate_topic_pages
        self.generate_journal_pages = generate_journal_pages
        self.generate_year_pages = generate_year_pages
        self.generate_moc = generate_moc
        self.author_folder = author_folder
        self.topic_folder = topic_folder
        self.journal_folder = journal_folder
        self.year_folder = year_folder
        self._jinja_template: Any = None
        if self.template_dir and _HAS_JINJA2:
            tpl_path = self.template_dir / "note.md.j2"
            if tpl_path.exists():
                self._jinja_template = JinjaTemplate(
                    tpl_path.read_text(encoding="utf-8")
                )

    def write(
        self,
        knowledge: ExtractedKnowledge,
        source_path: Path | None = None,
        zotero_key: str | None = None,
        category: str | None = None,
        quality_score: int | None = None,
        quality_issues: list[str] | None = None,
        needs_review: bool = False,
        research_tags: list[str] | None = None,
        suggestions: list[str] | None = None,
        citation_verification: dict | None = None,
        source_pdf: Path | None = None,
        source_pages: dict[int, str] | None = None,
    ) -> Path:
        """Render knowledge to a Markdown file and return the path."""
        filename = self._sanitize_filename(knowledge.title)
        note_path = self.output_dir / f"{filename}.md"

        page_links = ""
        if self.add_source_link and source_pdf is not None and source_pages:
            uri = source_pdf.resolve().as_uri()
            links = {
                page: f"[第 {page} 页](<{uri}#page={page}>)" for page in source_pages
            }
            page_links = "\n\n## 来源页（PDF 物理页）\n\n" + "\n".join(
                f"- {link}" for link in links.values()
            ) + "\n"
            normalized_pages = {
                page: " ".join(text.split()).casefold() for page, text in source_pages.items()
            }
            verified = []
            for i, finding in enumerate(knowledge.key_findings, start=1):
                evidence = " ".join(finding.evidence.split()).casefold()
                if len(evidence) < 12:
                    continue
                matches = [page for page, text in normalized_pages.items() if evidence in text]
                if len(matches) == 1:
                    verified.append(f"- 发现 {i}：{links[matches[0]]}")
            if verified:
                page_links += "\n证据原文定位（仅标注唯一匹配）\n\n" + "\n".join(verified) + "\n"

        if self.update_existing:
            with self._update_lock:
                if note_path.is_file() and self._is_same_source(note_path, source_path):
                    return self._append_note(note_path, knowledge, source_path, zotero_key, page_links)

        content = self._render_content(
            knowledge, source_path, zotero_key, category, quality_score, quality_issues,
            needs_review, research_tags=research_tags, suggestions=suggestions,
            citation_verification=citation_verification,
        )
        counter = 1
        while True:
            try:
                with note_path.open("x", encoding="utf-8") as file:
                    file.write(content + page_links)
                logger.info("Note generated: %s", note_path)
                return note_path
            except FileExistsError:
                # Atomically reserve a separate note for concurrent, same-title imports.
                note_path = self.output_dir / f"{filename} ({counter}).md"
                counter += 1

    def refresh_category(self, note_path: Path, category: str) -> bool:
        """Update the existing note's category, preserving all other bytes."""
        requested = Path(note_path).expanduser()
        with self._update_lock:
            if requested.is_symlink():
                raise ValueError("The linked note is not a regular note in this vault")
            target = requested.resolve(strict=True)
            if (target.suffix.lower() != ".md" or not target.is_file()
                    or not target.is_relative_to(self.output_dir.resolve())):
                raise ValueError("The linked note is not a regular note in this vault")
            original = target.read_bytes()
            bom = codecs.BOM_UTF8 if original.startswith(codecs.BOM_UTF8) else b""
            revised = bom + self._replace_note_category(
                original.decode("utf-8-sig"), category,
            ).encode("utf-8")
            if revised == original:
                return False
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(
                    dir=target.parent, prefix=".smartlit-", suffix=".tmp", delete=False,
                ) as file:
                    temporary = Path(file.name)
                    file.write(revised)
                    file.flush()
                    os.fsync(file.fileno())
                temporary.chmod(stat.S_IMODE(target.stat().st_mode))
                if target.read_bytes() != original:
                    raise ValueError("The note changed while it was being updated")
                os.replace(temporary, target)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            return True

    @staticmethod
    def _replace_note_category(text: str, category: str) -> str:
        lines = text.splitlines(keepends=True)
        if not lines or lines[0].rstrip("\r\n") != "---":
            raise ValueError("The existing note has no YAML metadata to update")
        end = next(
            (i for i, line in enumerate(lines[1:], start=1) if line.rstrip("\r\n") in {"---", "..."}),
            None,
        )
        if end is None:
            raise ValueError("The existing note's YAML metadata is incomplete")
        header = "".join(lines[1:end])
        try:
            mapping = yaml.compose(header, Loader=yaml.SafeLoader)
        except yaml.YAMLError as exc:
            raise ValueError("The existing note's YAML metadata is not valid") from exc
        if mapping is not None and (not isinstance(mapping, yaml.MappingNode) or mapping.flow_style):
            raise ValueError("The existing note needs block-style YAML metadata")
        matching = [
            (key, value) for key, value in (mapping.value if mapping else [])
            if isinstance(key, yaml.ScalarNode) and key.value == "category"
        ]
        if len(matching) > 1:
            raise ValueError("The existing note has multiple category fields")
        encoded = json.dumps(category, ensure_ascii=False)
        if matching:
            key, value = matching[0]
            first, last = value.start_mark.index, value.end_mark.index
            if (not isinstance(value, yaml.ScalarNode)
                    or value.start_mark.line != key.end_mark.line
                    or value.start_mark.line != value.end_mark.line
                    or first <= key.end_mark.index):
                raise ValueError("The existing category is not an editable one-line value")
            if header[first - 1] == ":":
                encoded = " " + encoded
            header = header[:first] + encoded + header[last:]
        else:
            newline = "\r\n" if lines[0].endswith("\r\n") else "\n"
            header += f"category: {encoded}{newline}"
        return lines[0] + header + "".join(lines[end:])

    @staticmethod
    def _is_same_source(note_path: Path, source_path: Path | None) -> bool:
        if source_path is None:
            return True  # Legacy callers without provenance opted into title-based updates.
        try:
            note = note_path.read_text(encoding="utf-8")
            if not note.startswith("---\n"):
                return False
            _, frontmatter, _ = note.split("---\n", 2)
            source = yaml.safe_load(frontmatter).get("source_file")
            return bool(source) and Path(source).resolve() == source_path.resolve()
        except (AttributeError, OSError, TypeError, ValueError, yaml.YAMLError):
            return False

    def _render_content(
        self, k: ExtractedKnowledge, source_path: Path | None,
        zotero_key: str | None = None, category: str | None = None,
        quality_score: int | None = None,
        quality_issues: list[str] | None = None,
        needs_review: bool = False,
        research_tags: list[str] | None = None,
        suggestions: list[str] | None = None,
        citation_verification: dict | None = None,
    ) -> str:
        if self._jinja_template:
            return self._jinja_template.render(
                knowledge=k, source_path=source_path,
                frontmatter=self._build_frontmatter_dict(k, source_path, category),
            )
        return self._render_template(k, source_path, zotero_key, category, quality_score, quality_issues, needs_review, research_tags=research_tags, suggestions=suggestions, citation_verification=citation_verification)

    def _append_note(
        self, note_path: Path, k: ExtractedKnowledge,
        source_path: Path | None, zotero_key: str | None, page_links: str = "",
    ) -> Path:
        separator = f"\n\n---\n\n## Updated ({datetime.now().strftime('%Y-%m-%d %H:%M')})\n\n"
        new_content = self._render_template(k, source_path, zotero_key)
        new_content = re.sub(r"^---\n.*?---\n", "", new_content, flags=re.DOTALL)
        existing = note_path.read_text(encoding="utf-8")
        note_path.write_text(existing + separator + new_content + page_links, encoding="utf-8")
        logger.info(f"Note updated: {note_path}")
        return note_path

    def _render_template(
        self, k: ExtractedKnowledge, source_path: Path | None,
        zotero_key: str | None = None, category: str | None = None,
        quality_score: int | None = None,
        quality_issues: list[str] | None = None,
        needs_review: bool = False,
        research_tags: list[str] | None = None,
        suggestions: list[str] | None = None,
        citation_verification: dict | None = None,
    ) -> str:
        sections: list[str] = []
        if self.add_frontmatter:
            sections.append(self._render_frontmatter(k, source_path, category, quality_score, quality_issues, needs_review, research_tags=research_tags, suggestions=suggestions, citation_status=self._get_citation_status(citation_verification)))

        sections.append(f"# {k.title}\n")

        meta: list[str] = []
        if k.authors:
            meta.append(f"**作者**: {', '.join(k.authors)}")
        if k.year:
            meta.append(f"**年份**: {k.year}")
        if k.doi:
            meta.append(f"**DOI**: {k.doi}")
        if k.keywords:
            tags = " ".join(f"#{kw.replace(' ', '_')}" for kw in k.keywords)
            meta.append(f"**标签**: {tags}")
        if zotero_key:
            meta.append(f"**Zotero**: [zotero:select/library/items/{zotero_key}]")
        if meta:
            sections.append("\n".join(meta) + "\n")

        sections.append(f"## 摘要\n\n{k.abstract_zh}\n")

        if k.key_findings:
            lines: list[str] = ["## 关键发现\n"]
            for i, finding in enumerate(k.key_findings, 1):
                cite_str = (
                    f" {''.join(f'[{c}]' for c in finding.citations)}" if finding.citations else ""
                )
                lines.append(f"### 发现 {i}\n")
                lines.append(f"- **结论**: {finding.statement}{cite_str}")
                lines.append(f"- **证据**: {finding.evidence}\n")
            sections.append("\n".join(lines))

        sections.append(f"## 方法论\n\n{k.methodology}\n")

        if k.limitations:
            sections.append("## 局限性\n\n" + "\n".join(f"- {l}" for l in k.limitations) + "\n")

        sections.append(f"## AI评估\n\n**相关度评分**: {k.relevance_score:.0%}\n")

        if self.add_source_link and source_path:
            if self.link_style == "wiki":
                sections.append(f"---\n源文件: [[{source_path.stem}]]\n")
            else:
                sections.append(f"---\n源文件: [{source_path.name}]({source_path})\n")

        return "\n".join(sections)

    @staticmethod
    def _get_citation_status(citation_verification: dict | None) -> str | None:
        """Derive citation_status from citation_verification dict."""
        if not citation_verification:
            return None
        invalid = citation_verification.get("invalid_count", 0)
        total = citation_verification.get("valid_count", 0) + invalid
        if total == 0:
            return "unverified"
        if invalid == 0:
            return "verified"
        return "partial"

    def _render_frontmatter(
        self, k: ExtractedKnowledge, source_path: Path | None = None, category: str | None = None,
        quality_score: int | None = None,
        quality_issues: list[str] | None = None,
        needs_review: bool = False,
        research_tags: list[str] | None = None,
        suggestions: list[str] | None = None,
        citation_status: str | None = None,
    ) -> str:
        lines = [
            "---",
            f'title: "{k.title}"',
            f"authors: {k.authors}",
            f"year: {k.year or 'unknown'}",
        ]
        if k.doi:
            lines.append(f'doi: "{k.doi}"')
        if k.keywords:
            lines.append(f"tags: {k.keywords}")
        lines.append(f"relevance: {k.relevance_score}")
        lines.append(f"processed_at: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        lines.append("type: literature")
        if category:
            lines.append('category: "' + category + '"')
        if research_tags:
            lines.append(f"research_tags: {research_tags}")
        lines.append("status: completed")
        if quality_score is not None:
            lines.append(f"quality_score: {quality_score}")
            lines.append(f"needs_review: {str(needs_review).lower()}")
            if quality_issues:
                lines.append(f"quality_issues: {quality_issues}")
            if suggestions:
                lines.append(f"suggestions: {suggestions}")
            if citation_status:
                lines.append(f'citation_status: {citation_status}')
        if source_path:
            lines.append("source_file: " + json.dumps(str(source_path), ensure_ascii=False))
        lines.append("---\n")
        return "\n".join(lines)

    def _build_frontmatter_dict(
        self, k: ExtractedKnowledge, source_path: Path | None = None, category: str | None = None,
    ) -> dict[str, Any]:
        d: dict[str, Any] = {
            "title": k.title, "authors": k.authors, "year": k.year,
            "doi": k.doi, "tags": k.keywords, "relevance": k.relevance_score,
            "processed_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "type": "literature", "status": "completed",
        }
        if source_path:
            d["source_file"] = str(source_path)
        return d

    def write_author_page(self, author: str, records: list) -> Path:
        """Generate author aggregation page listing all papers by the author."""
        folder = self.vault_path / self.author_folder
        folder.mkdir(parents=True, exist_ok=True)
        safe_name = self._sanitize_filename(author)
        note_path = folder / f"{safe_name}.md"

        lines = [f"---", f'title: "作者: {author}"', f"type: author", f"---"]
        lines.append(f"\n# {author}\n")
        lines.append(f"## 论文列表\n")
        for rec in records:
            title = getattr(rec, "title", None) or "未知标题"
            year = getattr(rec, "year", None) or "未知年份"
            link = f"[[{self._sanitize_filename(title)}]]"
            lines.append(f"- {link} ({year})")
        lines.append("")

        note_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("Author page generated: %s", note_path)
        return note_path

    def write_topic_page(self, topic: str, records: list) -> Path:
        """Generate research topic aggregation page."""
        folder = self.vault_path / self.topic_folder
        folder.mkdir(parents=True, exist_ok=True)
        safe_name = self._sanitize_filename(topic)
        note_path = folder / f"{safe_name}.md"

        lines = [f"---", f'title: "研究方向: {topic}"', f"type: topic", f"---"]
        lines.append(f"\n# {topic}\n")
        lines.append(f"## 相关论文\n")
        for rec in records:
            title = getattr(rec, "title", None) or "未知标题"
            year = getattr(rec, "year", None) or ""
            link = f"[[{self._sanitize_filename(title)}]]"
            lines.append(f"- {link} ({year})")
        lines.append("")

        note_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("Topic page generated: %s", note_path)
        return note_path

    def write_journal_page(self, journal: str, records: list) -> Path:
        """Generate journal aggregation page."""
        folder = self.vault_path / self.journal_folder
        folder.mkdir(parents=True, exist_ok=True)
        safe_name = self._sanitize_filename(journal)
        note_path = folder / f"{safe_name}.md"

        lines = [f"---", f'title: "期刊: {journal}"', f"type: journal", f"---"]
        lines.append(f"\n# {journal}\n")
        lines.append(f"## 论文列表\n")
        for rec in records:
            title = getattr(rec, "title", None) or "未知标题"
            year = getattr(rec, "year", None) or ""
            link = f"[[{self._sanitize_filename(title)}]]"
            lines.append(f"- {link} ({year})")
        lines.append("")

        note_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("Journal page generated: %s", note_path)
        return note_path

    def write_year_page(self, year: int, records: list) -> Path:
        """Generate year aggregation page."""
        folder = self.vault_path / self.year_folder
        folder.mkdir(parents=True, exist_ok=True)
        note_path = folder / f"{year}.md"

        lines = [f"---", f'title: "年份: {year}"', f"type: year", f"---"]
        lines.append(f"\n# {year} 年\n")
        lines.append(f"## 该年论文\n")
        for rec in records:
            title = getattr(rec, "title", None) or "未知标题"
            link = f"[[{self._sanitize_filename(title)}]]"
            lines.append(f"- {link}")
        lines.append("")

        note_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("Year page generated: %s", note_path)
        return note_path

    def build_graph(self, records: list) -> dict[str, list[Path]]:
        """Build/update the knowledge graph from a list of LiteratureRecord.

        Returns dict of generated page paths grouped by type.
        """
        generated: dict[str, list[Path]] = {
            "authors": [], "topics": [], "journals": [], "years": [], "moc": [],
        }

        # Collect unique values
        authors_map: dict[str, list] = {}
        topics_map: dict[str, list] = {}
        journals_map: dict[str, list] = {}
        years_map: dict[int, list] = {}

        for rec in records:
            for author in (getattr(rec, "authors", None) or []):
                authors_map.setdefault(author, []).append(rec)
            for tag in (getattr(rec, "research_tags", None) or []):
                topics_map.setdefault(tag, []).append(rec)
            journal = getattr(rec, "journal", None)
            if journal:
                journals_map.setdefault(journal, []).append(rec)
            year = getattr(rec, "year", None)
            if year:
                years_map.setdefault(year, []).append(rec)

        # Generate pages
        if self.generate_author_pages:
            for author, recs in authors_map.items():
                generated["authors"].append(self.write_author_page(author, recs))

        if self.generate_topic_pages:
            for topic, recs in topics_map.items():
                generated["topics"].append(self.write_topic_page(topic, recs))

        if self.generate_journal_pages:
            for journal, recs in journals_map.items():
                generated["journals"].append(self.write_journal_page(journal, recs))

        if self.generate_year_pages:
            for year, recs in sorted(years_map.items()):
                generated["years"].append(self.write_year_page(year, recs))

        # Build MOC
        if self.generate_moc:
            moc_path = self._build_moc(authors_map, topics_map, journals_map, years_map)
            generated["moc"].append(moc_path)

        logger.info("Knowledge graph built: %s", {k: len(v) for k, v in generated.items()})
        return generated

    def build_graph_incremental(self, records: list, changed_records: list) -> dict[str, list[Path]]:
        """Build/update knowledge graph incrementally.

        Only regenerates aggregation pages affected by *changed_records*.
        MOC index page is always fully rebuilt.
        """
        generated: dict[str, list[Path]] = {
            "authors": [], "topics": [], "journals": [], "years": [], "moc": [],
        }

        if not changed_records:
            return generated

        # Collect unique values from changed records only
        changed_authors: set[str] = set()
        changed_topics: set[str] = set()
        changed_journals: set[str] = set()
        changed_years: set[int] = set()

        for rec in changed_records:
            for author in (getattr(rec, "authors", None) or []):
                changed_authors.add(author)
            for tag in (getattr(rec, "research_tags", None) or []):
                changed_topics.add(tag)
            journal = getattr(rec, "journal", None)
            if journal:
                changed_journals.add(journal)
            year = getattr(rec, "year", None)
            if year:
                changed_years.add(year)

        # Build full maps from all records
        authors_map: dict[str, list] = {}
        topics_map: dict[str, list] = {}
        journals_map: dict[str, list] = {}
        years_map: dict[int, list] = {}

        for rec in records:
            for author in (getattr(rec, "authors", None) or []):
                authors_map.setdefault(author, []).append(rec)
            for tag in (getattr(rec, "research_tags", None) or []):
                topics_map.setdefault(tag, []).append(rec)
            journal = getattr(rec, "journal", None)
            if journal:
                journals_map.setdefault(journal, []).append(rec)
            year = getattr(rec, "year", None)
            if year:
                years_map.setdefault(year, []).append(rec)

        # Only regenerate affected pages
        if self.generate_author_pages:
            for author in changed_authors:
                if author in authors_map:
                    generated["authors"].append(self.write_author_page(author, authors_map[author]))

        if self.generate_topic_pages:
            for topic in changed_topics:
                if topic in topics_map:
                    generated["topics"].append(self.write_topic_page(topic, topics_map[topic]))

        if self.generate_journal_pages:
            for journal in changed_journals:
                if journal in journals_map:
                    generated["journals"].append(self.write_journal_page(journal, journals_map[journal]))

        if self.generate_year_pages:
            for year in changed_years:
                if year in years_map:
                    generated["years"].append(self.write_year_page(year, years_map[year]))

        # MOC always fully rebuilt
        if self.generate_moc:
            moc_path = self._build_moc(authors_map, topics_map, journals_map, years_map)
            generated["moc"].append(moc_path)

        logger.info("Incremental graph update: %s", {k: len(v) for k, v in generated.items()})
        return generated
    def _build_moc(
        self,
        authors_map: dict[str, list],
        topics_map: dict[str, list],
        journals_map: dict[str, list],
        years_map: dict[int, list],
    ) -> Path:
        """Build Map of Content (MOC) index page."""
        moc_path = self.vault_path / "MOC-文献知识图谱.md"

        lines = [
            "---",
            'title: "文献知识图谱 MOC"',
            "type: moc",
            "---",
            "",
            "# 文献知识图谱 MOC",
            "",
            f"共 {sum(len(v) for v in authors_map.values())} 篇文献",
            "",
            "## 作者索引",
            "",
        ]
        for author in sorted(authors_map.keys()):
            safe = self._sanitize_filename(author)
            lines.append(f"- [[{safe}|{author}]] ({len(authors_map[author])}篇)")

        lines.extend(["", "## 研究方向索引", ""])
        for topic in sorted(topics_map.keys()):
            safe = self._sanitize_filename(topic)
            lines.append(f"- [[{safe}|{topic}]] ({len(topics_map[topic])}篇)")

        lines.extend(["", "## 期刊索引", ""])
        for journal in sorted(journals_map.keys()):
            safe = self._sanitize_filename(journal)
            lines.append(f"- [[{safe}|{journal}]] ({len(journals_map[journal])}篇)")

        lines.extend(["", "## 年份索引", ""])
        for year in sorted(years_map.keys()):
            lines.append(f"- [[{year}|{year}年]] ({len(years_map[year])}篇)")

        lines.append("")
        moc_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("MOC page generated: %s", moc_path)
        return moc_path

    @staticmethod
    def _sanitize_filename(title: str) -> str:
        sanitized = re.sub(r'[<>:"/\\|?*]', "", title)
        sanitized = re.sub(r"[\x00-\x1f]", "", sanitized)
        if len(sanitized) > 200:
            sanitized = sanitized[:200]
        return sanitized.strip() or "untitled"
