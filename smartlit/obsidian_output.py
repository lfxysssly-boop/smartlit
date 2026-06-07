"""Enhanced Obsidian output with Dataview, Jinja2, Zotero links, update support."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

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
    ) -> None:
        self.vault_path = Path(vault_path).expanduser()
        self.output_dir = self.vault_path / output_folder
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.link_style = link_style
        self.add_frontmatter = add_frontmatter
        self.add_source_link = add_source_link
        self.template_dir = Path(template_dir) if template_dir else None
        self.update_existing = update_existing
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
    ) -> Path:
        """Render knowledge to a Markdown file and return the path."""
        filename = self._sanitize_filename(knowledge.title)
        note_path = self.output_dir / f"{filename}.md"

        if self.update_existing and note_path.exists():
            return self._append_note(note_path, knowledge, source_path, zotero_key)

        counter = 1
        while note_path.exists():
            note_path = self.output_dir / f"{filename} ({counter}).md"
            counter += 1

        content = self._render_content(knowledge, source_path, zotero_key, category)
        note_path.write_text(content, encoding="utf-8")
        logger.info(f"Note generated: {note_path}")
        return note_path

    def _render_content(
        self, k: ExtractedKnowledge, source_path: Path | None,
        zotero_key: str | None = None, category: str | None = None,
    ) -> str:
        if self._jinja_template:
            return self._jinja_template.render(
                knowledge=k, source_path=source_path,
                frontmatter=self._build_frontmatter_dict(k, source_path, category),
            )
        return self._render_template(k, source_path, zotero_key, category)

    def _append_note(
        self, note_path: Path, k: ExtractedKnowledge,
        source_path: Path | None, zotero_key: str | None,
    ) -> Path:
        separator = f"\n\n---\n\n## Updated ({datetime.now().strftime('%Y-%m-%d %H:%M')})\n\n"
        new_content = self._render_template(k, source_path, zotero_key)
        new_content = re.sub(r"^---\n.*?---\n", "", new_content, flags=re.DOTALL)
        existing = note_path.read_text(encoding="utf-8")
        note_path.write_text(existing + separator + new_content, encoding="utf-8")
        logger.info(f"Note updated: {note_path}")
        return note_path

    def _render_template(
        self, k: ExtractedKnowledge, source_path: Path | None,
        zotero_key: str | None = None, category: str | None = None,
    ) -> str:
        sections: list[str] = []
        if self.add_frontmatter:
            sections.append(self._render_frontmatter(k, source_path, category))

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

    def _render_frontmatter(
        self, k: ExtractedKnowledge, source_path: Path | None = None, category: str | None = None,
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
        lines.append("status: completed")
        if source_path:
            lines.append(f'source_file: "{source_path}"')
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

    @staticmethod
    def _sanitize_filename(title: str) -> str:
        sanitized = re.sub(r'[<>:"/\\|?*]', "", title)
        sanitized = re.sub(r"[\x00-\x1f]", "", sanitized)
        if len(sanitized) > 200:
            sanitized = sanitized[:200]
        return sanitized.strip() or "untitled"
