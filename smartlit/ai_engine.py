"""AI knowledge extraction engine using LiteLLM + Instructor."""
from __future__ import annotations

import os
import re
import hashlib
from pathlib import Path
from typing import Any

from prompts.extraction_schemas import ExtractedKnowledge
from smartlit.cache import AICache
from smartlit.prompt_manager import PromptManager
from smartlit.utils.logger import setup_logger
from smartlit.utils.validators import validate_citation_format

logger = setup_logger("smartlit.ai_engine")

# --- Optional runtime dependencies ---
try:
    import instructor
    from litellm import completion as litellm_completion

    _DEPS_AVAILABLE = True
except ImportError:
    instructor = None  # type: ignore[assignment]
    litellm_completion = None  # type: ignore[assignment]
    _DEPS_AVAILABLE = False


# --- Discipline auto-detection from file name / path / metadata ---

# Maps keyword patterns to template names (order matters: first match wins).
_DISCIPLINE_PATTERNS: list[tuple[str, list[str]]] = [
    ("medical",    ["medical", "medicine", "clinical", "hospital", "patient", "drug",
                    "医学", "临床", "药物", "患者", "治疗"]),
    ("philosophy", ["philosophy", "logic", "ethics", "metaphysics", "哲学", "逻辑", "伦理"]),
    ("economics",  ["economics", "economy", "finance", "market", "trade",
                    "经济", "金融", "市场", "贸易"]),
    ("law",        ["law", "legal", "judicial", "court", "法学", "法律", "司法"]),
    ("education",  ["education", "pedagogy", "teaching", "curriculum",
                    "教育", "教学", "课程"]),
    ("literature", ["literature", "poetry", "novel", "fiction", "文学", "诗歌", "小说"]),
    ("history",    ["history", "historical", "archaeology", "历史", "考古"]),
    ("science",    ["physics", "chemistry", "biology", "mathematics", "astronomy",
                    "物理", "化学", "生物", "数学", "天文"]),
    ("engineering",["engineering", "computer", "software", "hardware", "robot",
                    "工程", "计算机", "软件", "硬件", "机器人"]),
    ("agriculture",["agriculture", "farming", "crop", "soil", "农业", "作物", "土壤"]),
    ("military",   ["military", "defense", "strategy", "war", "军事", "国防", "战略"]),
    ("management", ["management", "business", "organization", "leadership",
                    "管理", "商业", "组织", "领导"]),
    ("art",        ["art", "design", "music", "painting", "sculpture",
                    "艺术", "设计", "音乐", "绘画", "雕塑"]),
]


def detect_discipline(
    file_path: str | Path | None = None,
    title: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> str | None:
    """Auto-detect academic discipline from file name, title, or metadata.

    Returns the matching template name, or ``None`` if no confident match.
    """
    # Build a combined text blob to search (lowercased).
    parts: list[str] = []
    if file_path:
        parts.append(str(file_path))
    if title:
        parts.append(title)
    if metadata:
        parts.extend(str(v) for v in metadata.values() if v)
    blob = " ".join(parts).lower()

    if not blob.strip():
        return None

    for template_name, keywords in _DISCIPLINE_PATTERNS:
        for kw in keywords:
            # Use word boundary for Latin keywords, simple contains for CJK
            if any(ord(c) > 0x2E80 for c in kw):
                if kw in blob:
                    return template_name
            elif re.search(r"(?:^|[\s/_.-])" + re.escape(kw) + r"(?:[\s/_.-]|$)", blob):
                return template_name
    return None


class AIEngine:
    """LiteLLM + Instructor driven AI knowledge extraction engine."""

    def __init__(self, model: str = "gpt-4o-mini", api_base: str | None = None,
                 api_key_env: str = "OPENAI_API_KEY", temperature: float = 0.1,
                 max_retries: int = 3, timeout_seconds: int = 120,
                 cache: AICache | None = None,
                 prompt_manager: PromptManager | None = None,
                 default_template: str = "default"):
        self.model = model
        self.api_base = api_base
        self.api_key_env = api_key_env
        self.temperature = temperature
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds
        self.cache = cache
        self.default_template = default_template
        # PromptManager integration
        self.prompt_manager = prompt_manager
        if self.prompt_manager is None:
            prompt_dir = Path(__file__).parent.parent / "prompts"
            self.prompt_manager = PromptManager(template_dir=prompt_dir)
        # Legacy fallback system prompt
        prompt_path = Path(__file__).parent.parent / "prompts" / "system_default.txt"
        self.system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""

    def extract(self, content: str, granularity: str = "abstract",
                custom_prompt: str | None = None,
                source_citations: list[str] | None = None,
                file_id: str | None = None,
                file_path: str | Path | None = None,
                title: str | None = None,
                authors: list[str] | None = None,
                year: int | None = None,
                metadata: dict[str, Any] | None = None) -> ExtractedKnowledge | None:
        """Extract structured knowledge from literature content.

        Parameters
        ----------
        content:
            The text content to extract from.
        granularity:
            Extraction granularity level.
        custom_prompt:
            Override system prompt (bypasses PromptManager).
        source_citations:
            Citation numbers from source for validation.
        file_id:
            File identifier for cache lookup.
        file_path:
            Original file path (used for discipline detection).
        title:
            Document title (used for discipline detection and template rendering).
        authors:
            Document authors (used for template rendering).
        year:
            Publication year (used for template rendering).
        metadata:
            Extra metadata dict (used for discipline detection).
        """
        try:
            trimmed = self._trim_content(content, granularity)
            logger.info(f"Starting AI extraction (granularity={granularity}, length={len(trimmed)})")

            # --- Resolve system prompt and user prompt via PromptManager ---
            if custom_prompt:
                system_msg = custom_prompt
                user_msg = trimmed
            else:
                template_name = self._resolve_template(file_path, title, metadata)
                tmpl = self.prompt_manager.get_template(template_name)
                system_msg = tmpl["system_prompt"]
                render_vars = {
                    "title": title or "Unknown",
                    "authors": ", ".join(authors) if authors else "Unknown",
                    "year": year or "Unknown",
                    "content": trimmed,
                }
                user_msg = self.prompt_manager.render(template_name, render_vars)

            prompt_hash = self.get_prompt_hash(system_msg + user_msg)

            # --- cache lookup ---
            if self.cache and file_id:
                cached = self.cache.get(file_id, self.model, prompt_hash, granularity)
                if cached is not None:
                    logger.info(f"Cache hit for file_id={file_id}")
                    return ExtractedKnowledge(**cached)

            raw = self._call_llm(system_msg, user_msg)
            result = raw if isinstance(raw, ExtractedKnowledge) else ExtractedKnowledge(**raw)

            if source_citations and result:
                self._validate_citations(result, source_citations)

            # --- cache store ---
            if self.cache and file_id and result is not None:
                self.cache.put(file_id, self.model, prompt_hash, granularity,
                               result.model_dump())

            logger.info(f"AI extraction complete: {result.title}")
            return result
        except Exception as e:
            logger.error(f"AI extraction failed: {e}")
            return None

    def _resolve_template(
        self,
        file_path: str | Path | None = None,
        title: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Pick the best template name: auto-detect discipline, fall back to default."""
        detected = detect_discipline(file_path=file_path, title=title, metadata=metadata)
        if detected:
            # Verify the template actually exists before using it
            available = {t["name"] for t in self.prompt_manager.list_templates()}
            if detected in available:
                logger.info("Auto-detected discipline template: '%s'", detected)
                return detected
            logger.debug("Detected '%s' but template not available; using default.", detected)
        return self.default_template

    def _trim_content(self, content: str, granularity: str) -> str:
        """Trim content by granularity level."""
        if granularity == "abstract":
            match = re.search(
                r'(?i)(?:abstract|摘要)[:\s]*\n*(.*?)(?=\n\s*(?:##|\d+\.|\bintroduction\b|\bkeywords\b|\b引言\b|\b关键词\b))',
                content, re.DOTALL
            )
            if match:
                return match.group(1).strip()
            return content[:2000]
        elif granularity == "full_text":
            return content
        else:
            return content[:5000]

    def _call_llm(self, system_prompt: str, user_content: str) -> ExtractedKnowledge:
        """Call LLM via LiteLLM with Instructor for structured output."""
        if not _DEPS_AVAILABLE:
            raise ImportError(
                "LiteLLM and/or instructor are not installed. "
                "Install them with:  pip install litellm instructor"
            )

        api_key = os.environ.get(self.api_key_env)
        if not api_key:
            raise EnvironmentError(
                f"API key environment variable '{self.api_key_env}' is not set. "
                f"Export it before running:  $env:{self.api_key_env} = 'sk-...'"
            )

        client = instructor.from_litellm(litellm_completion)

        kwargs: dict = {
            "model": self.model,
            "max_retries": self.max_retries,
            "temperature": self.temperature,
            "timeout": self.timeout_seconds,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "response_model": ExtractedKnowledge,
        }

        if self.api_base:
            kwargs["api_base"] = self.api_base

        result: ExtractedKnowledge = client.chat.completions.create(**kwargs)
        return result

    def _validate_citations(self, result: ExtractedKnowledge, source_citations: list[str]):
        """Validate that AI output citations exist in source."""
        for finding in result.key_findings:
            for cite_num in finding.citations:
                if str(cite_num) not in source_citations:
                    logger.warning(f"Citation validation warning: AI cited [{cite_num}] not found in source")

    @staticmethod
    def get_prompt_hash(prompt: str) -> str:
        """Calculate prompt hash for cache key."""
        return hashlib.md5(prompt.encode()).hexdigest()[:8]


