"""AI knowledge extraction engine using LiteLLM + Instructor."""
from __future__ import annotations
import os
import re
import hashlib
from pathlib import Path
from prompts.extraction_schemas import ExtractedKnowledge
from smartlit.utils.logger import setup_logger
from smartlit.utils.validators import validate_citation_format

logger = setup_logger("smartlit.ai_engine")


class AIEngine:
    """LiteLLM + Instructor driven AI knowledge extraction engine."""

    def __init__(self, model: str = "gpt-4o-mini", api_base: str | None = None,
                 api_key_env: str = "OPENAI_API_KEY", temperature: float = 0.1,
                 max_retries: int = 3, timeout_seconds: int = 120):
        self.model = model
        self.api_base = api_base
        self.api_key_env = api_key_env
        self.temperature = temperature
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds
        # Load system prompt
        prompt_path = Path(__file__).parent.parent / "prompts" / "system_default.txt"
        self.system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""

    def extract(self, content: str, granularity: str = "abstract",
                custom_prompt: str | None = None,
                source_citations: list[str] | None = None) -> ExtractedKnowledge | None:
        """Extract structured knowledge from literature content."""
        try:
            trimmed = self._trim_content(content, granularity)
            logger.info(f"Starting AI extraction (granularity={granularity}, length={len(trimmed)})")
            system_msg = custom_prompt or self.system_prompt
            raw = self._call_llm(system_msg, trimmed)
            result = raw if isinstance(raw, ExtractedKnowledge) else ExtractedKnowledge(**raw)
            if source_citations and result:
                self._validate_citations(result, source_citations)
            logger.info(f"AI extraction complete: {result.title}")
            return result
        except Exception as e:
            logger.error(f"AI extraction failed: {e}")
            return None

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
        """Call LLM with Instructor for structured output. STUB for Phase 1."""
        raise NotImplementedError("LLM integration stub — configure API key and install instructor")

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
