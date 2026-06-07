"""AI knowledge extraction engine using LiteLLM + Instructor."""
from __future__ import annotations
import os
import re
import hashlib
from pathlib import Path
from prompts.extraction_schemas import ExtractedKnowledge
from smartlit.cache import AICache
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


class AIEngine:
    """LiteLLM + Instructor driven AI knowledge extraction engine."""

    def __init__(self, model: str = "gpt-4o-mini", api_base: str | None = None,
                 api_key_env: str = "OPENAI_API_KEY", temperature: float = 0.1,
                 max_retries: int = 3, timeout_seconds: int = 120,
                 cache: AICache | None = None):
        self.model = model
        self.api_base = api_base
        self.api_key_env = api_key_env
        self.temperature = temperature
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds
        self.cache = cache
        # Load system prompt
        prompt_path = Path(__file__).parent.parent / "prompts" / "system_default.txt"
        self.system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else ""

    def extract(self, content: str, granularity: str = "abstract",
                custom_prompt: str | None = None,
                source_citations: list[str] | None = None,
                file_id: str | None = None) -> ExtractedKnowledge | None:
        """Extract structured knowledge from literature content."""
        try:
            trimmed = self._trim_content(content, granularity)
            logger.info(f"Starting AI extraction (granularity={granularity}, length={len(trimmed)})")

            system_msg = custom_prompt or self.system_prompt
            prompt_hash = self.get_prompt_hash(system_msg)

            # --- cache lookup ---
            if self.cache and file_id:
                cached = self.cache.get(file_id, self.model, prompt_hash, granularity)
                if cached is not None:
                    logger.info(f"Cache hit for file_id={file_id}")
                    return ExtractedKnowledge(**cached)

            raw = self._call_llm(system_msg, trimmed)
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

        # Patch litellm.completion through instructor for structured output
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