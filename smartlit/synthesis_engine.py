"""Synthesis generation engine for SmartLit (Phase 3 P3.5).

Generates academic synthesis documents from multiple literature sources.
Supports four synthesis types with citation verification.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from smartlit.config import SmartLitConfig
from smartlit.db import Database
from smartlit.utils.logger import setup_logger
from smartlit.llm_utils import call_llm

logger = setup_logger("smartlit.synthesis_engine")

try:
    from litellm import completion as litellm_completion
    _LITELLM_AVAILABLE = True
except ImportError:
    _LITELLM_AVAILABLE = False

# Synthesis type definitions
SYNTHESIS_TYPES: dict[str, dict[str, str]] = {
    "research_status": {
        "label": "研究现状综述",
        "description": "Overview of current research status",
        "instruction": "请撰写一份关于该领域研究现状的综述，涵盖主要研究方向、关键发现和当前热点。",
    },
    "method_comparison": {
        "label": "方法论横向对比",
        "description": "Cross-literature methodology comparison",
        "instruction": "请对以下文献中的研究方法进行横向对比分析，比较各方法的优缺点、适用场景和效果。",
    },
    "literature_review": {
        "label": "文献综述",
        "description": "Comprehensive literature review",
        "instruction": "请根据以下文献撰写一份系统的文献综述，包括引言、主体和结论。",
    },
    "gap_analysis": {
        "label": "研究空白分析",
        "description": "Research gap and future direction analysis",
        "instruction": "请分析以下文献所揭示的研究空白，识别尚未解决的问题，并提出未来研究方向。",
    },
}

# Prompt template
_SYNTHESIS_PROMPT = """你是学术综述写作专家。请基于以下 {n} 篇论文，撰写一篇 {type_label}。

论文列表:
{literature_list}

{instruction}

要求:
1. 结构: 引言 -> 主体 -> 结论
2. 每个论断必须标注来源编号 [1] [2] 等
3. 语言: {language}
4. 保持客观的学术风格
5. 在结论中指出研究空白和未来方向
"""


class SynthesisEngine:
    """Synthesis generation engine using LLM."""

    def __init__(self, config: SmartLitConfig | None = None):
        self.config = config or SmartLitConfig()

    def generate(
        self,
        file_ids: list[str],
        synthesis_type: str = "literature_review",
        language: str = "zh",
        length: str = "standard",
        verify_citations: bool = True,
    ) -> dict[str, Any]:
        """Generate a synthesis document from selected literature.

        Returns dict with keys:
            title, content, citations, model_used, tokens_used, verified
        """
        synthesis_id = str(uuid.uuid4())[:8]

        # Validate type
        if synthesis_type not in SYNTHESIS_TYPES:
            synthesis_type = "literature_review"
        type_info = SYNTHESIS_TYPES[synthesis_type]

        # Get records from DB
        db = Database(self.config.database.path)
        records = []
        for fid in file_ids:
            rec = db.get_record(fid)
            if rec:
                records.append(rec)
        db.close()

        if not records:
            return {
                "title": f"{type_info['label']} - {synthesis_id}",
                "content": "未找到指定的文献记录。请检查文件ID是否正确。",
                "citations": [],
                "model_used": "none",
                "tokens_used": 0,
                "verified": False,
            }

        # Build literature list for prompt
        lit_parts: list[str] = []
        citations: list[dict[str, Any]] = []
        for i, rec in enumerate(records, 1):
            title = rec.title or f"Untitled ({rec.file_id})"
            authors = ", ".join(rec.authors) if rec.authors else "Unknown"
            year = rec.year or "N/A"
            abstract = ""
            if rec.ai_output_path and rec.ai_output_path.exists():
                try:
                    data = json.loads(rec.ai_output_path.read_text(encoding="utf-8"))
                    abstract = data.get("abstract", "")[:500]
                except Exception as exc:
                    logger.warning("Synthesis data extraction failed: %s", exc)

            lit_parts.append(f"[{i}] {title}\n作者: {authors}\n年份: {year}\n摘要: {abstract}")
            citations.append({
                "index": i,
                "title": title,
                "authors": authors,
                "year": year,
            })

        literature_list = "\n\n".join(lit_parts)

        # Length instruction
        length_map = {"short": "约500字", "standard": "约1500字", "long": "约3000字"}
        length_hint = length_map.get(length, "约1500字")

        lang_label = "中文" if language == "zh" else "English"

        prompt = _SYNTHESIS_PROMPT.format(
            n=len(records),
            type_label=type_info["label"],
            literature_list=literature_list,
            instruction=type_info["instruction"] + f"\n篇幅: {length_hint}",
            language=lang_label,
        )

        # Call LLM
        content, model_used, tokens_used = self._call_llm(prompt)

        # Verify citations
        verified = False
        if verify_citations:
            verified = self._verify_citations(content, len(records))

        # Generate title
        title = f"{type_info['label']}: {records[0].title or '学术综述'}"

        return {
            "title": title[:200],
            "content": content,
            "citations": citations,
            "model_used": model_used,
            "tokens_used": tokens_used,
            "verified": verified,
        }

    def _call_llm(self, prompt: str) -> tuple[str, str, int]:
        """Delegate to shared LLM utility with synthesis-specific defaults."""
        return call_llm(self.config, prompt, temperature=0.3, max_tokens=4096)

    @staticmethod
    def _verify_citations(content: str, num_sources: int) -> bool:
        """Check that citations in content reference valid source indices."""
        if not content or num_sources == 0:
            return False
        citations = re.findall(r"\[(\d+)\]", content)
        if not citations:
            return False
        valid = sum(1 for c in citations if 1 <= int(c) <= num_sources)
        return valid == len(citations)
