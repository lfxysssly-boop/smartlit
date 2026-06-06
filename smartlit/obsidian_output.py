"""Generate Obsidian-compatible Markdown notes from extracted knowledge."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from prompts.extraction_schemas import ExtractedKnowledge
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.obsidian_output")


class ObsidianWriter:
    """Write ExtractedKnowledge as Obsidian-flavoured Markdown notes."""

    def __init__(
        self,
        vault_path: str,
        output_folder: str = "文献笔记",
        link_style: str = "wiki",
        add_frontmatter: bool = True,
        add_source_link: bool = True,
    ) -> None:
        self.vault_path = Path(vault_path).expanduser()
        self.output_dir = self.vault_path / output_folder
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.link_style = link_style
        self.add_frontmatter = add_frontmatter
        self.add_source_link = add_source_link

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def write(self, knowledge: ExtractedKnowledge, source_path: Path | None = None) -> Path:
        """Render *knowledge* to a Markdown file and return the path."""
        filename = self._sanitize_filename(knowledge.title)
        note_path = self.output_dir / f"{filename}.md"
        counter = 1
        while note_path.exists():
            note_path = self.output_dir / f"{filename} ({counter}).md"
            counter += 1

        content = self._render_template(knowledge, source_path)
        note_path.write_text(content, encoding="utf-8")
        logger.info(f"Note generated: {note_path}")
        return note_path

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _render_template(self, k: ExtractedKnowledge, source_path: Path | None) -> str:
        sections: list[str] = []

        if self.add_frontmatter:
            sections.append(self._render_frontmatter(k))

        sections.append(f"# {k.title}\n")

        # Meta block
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
        if meta:
            sections.append("\n".join(meta) + "\n")

        sections.append(f"## 摘要\n\n{k.abstract_zh}\n")

        # Key findings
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
                sections.append(f"---\n📎 源文件: [[{source_path.stem}]]\n")
            else:
                sections.append(f"---\n📎 源文件: [{source_path.name}]({source_path})\n")

        return "\n".join(sections)

    def _render_frontmatter(self, k: ExtractedKnowledge) -> str:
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
        lines.append("---\n")
        return "\n".join(lines)

    @staticmethod
    def _sanitize_filename(title: str) -> str:
        """Remove characters that are illegal in Windows/macOS/Linux filenames."""
        sanitized = re.sub(r'[<>:"/\\|?*]', "", title)
        sanitized = re.sub(r"[\x00-\x1f]", "", sanitized)
        if len(sanitized) > 200:
            sanitized = sanitized[:200]
        return sanitized.strip() or "untitled"
