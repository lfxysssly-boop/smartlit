"""RAG Question-Answering engine for SmartLit (Phase 3 P3.4).

Three-layer anti-hallucination:
  1. Retrieval: fetch relevant fragments from ChromaDB with source metadata
  2. Generation: LLM must cite source numbers [1] [2] etc.
  3. Verification: post-generation check that citations actually exist
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from smartlit.config import SmartLitConfig
from smartlit.vector_store import VectorStore
from smartlit.utils.logger import setup_logger
from smartlit.llm_utils import call_llm

logger = setup_logger("smartlit.rag_engine")

try:
    from litellm import completion as litellm_completion
    _LITELLM_AVAILABLE = True
except ImportError:
    _LITELLM_AVAILABLE = False

# --- Prompt template (Chinese academic) ---
_RAG_PROMPT_ZH = """你是 SmartLit 学术文献分析助手。请根据以下检索到的文献片段回答用户问题。

检索结果:
{sources}

用户问题: {question}

要求:
1. 仅基于提供的文献内容回答，不得编造信息
2. 每个关键论断必须标注来源编号 [1] [2] 等
3. 如果文献信息不足，请明确说明未找到相关信息
4. 使用中文回答，保持学术严谨性
"""

_RAG_PROMPT_EN = """You are SmartLit academic literature analysis assistant. Answer the user question based on the retrieved literature fragments below.

Retrieved results:
{sources}

User question: {question}

Requirements:
1. Only answer based on provided literature, do not fabricate information
2. Every key assertion must cite source number [1] [2] etc.
3. If literature is insufficient, clearly state no relevant info found
4. Maintain academic rigor
"""


class RAGEngine:
    """RAG question-answering engine backed by ChromaDB + LiteLLM."""

    def __init__(
        self,
        vector_store: VectorStore,
        config: SmartLitConfig | None = None,
    ):
        self.vector_store = vector_store
        self.config = config or SmartLitConfig()

    def query(
        self,
        question: str,
        scope: str = "all",  # TODO: scope filtering not yet implemented; reserved for future per-collection queries
        top_k: int = 5,
        include_sources: bool = True,
        language: str = "zh",
    ) -> dict[str, Any]:
        """Execute a RAG query with three-layer anti-hallucination.

        Returns dict with keys:
            query_id, answer, confidence, sources, model, tokens_used
        """
        query_id = str(uuid.uuid4())[:8]

        # --- Layer 1: Retrieval ---
        results = self.vector_store.query(query_text=question, top_k=top_k)

        if not results:
            return {
                "query_id": query_id,
                "answer": "未在知识库中找到与问题相关的文献内容。请先处理并索引相关文献。",
                "confidence": 0.0,
                "sources": [],
                "model": "none",
                "tokens_used": 0,
            }

        # Build sources text for the prompt
        sources_text_parts: list[str] = []
        source_items: list[dict[str, Any]] = []
        for i, r in enumerate(results, 1):
            doc = r.get("document", "")
            meta = r.get("metadata", {})
            title = meta.get("title", f"Source {i}")
            relevance = 1.0 - r.get("distance", 0.0)  # convert distance to relevance
            relevance = max(0.0, min(1.0, relevance))

            sources_text_parts.append(f"[{i}] {title}\n{doc}")
            source_items.append({
                "index": i,
                "title": title,
                "excerpt": doc[:300],
                "relevance": round(relevance, 3),
                "id": r.get("id", ""),
            })

        sources_text = "\n\n".join(sources_text_parts)

        # --- Layer 2: Generation ---
        prompt_tpl = _RAG_PROMPT_ZH if language == "zh" else _RAG_PROMPT_EN
        prompt = prompt_tpl.format(sources=sources_text, question=question)

        answer, model_used, tokens_used = self._call_llm(prompt)

        # --- Layer 3: Verification ---
        confidence = self._verify_citations(answer, len(results))

        result: dict[str, Any] = {
            "query_id": query_id,
            "answer": answer,
            "confidence": confidence,
            "model": model_used,
            "tokens_used": tokens_used,
        }
        if include_sources:
            result["sources"] = source_items

        return result

    # --- Internal helpers ---

    def _call_llm(self, prompt: str) -> tuple[str, str, int]:
        """Delegate to shared LLM utility with RAG-specific defaults."""
        return call_llm(self.config, prompt, temperature=0.3, max_tokens=2048)

    @staticmethod
    def _verify_citations(answer: str, num_sources: int) -> float:
        """Verify that citations in the answer reference valid source indices.

        Returns a confidence score between 0 and 1.
        """
        if not answer or num_sources == 0:
            return 0.0

        citations = re.findall(r"\[(\d+)\]", answer)
        if not citations:
            # No citations found - lower confidence
            return 0.3

        valid = sum(1 for c in citations if 1 <= int(c) <= num_sources)
        total = len(citations)

        if total == 0:
            return 0.3

        citation_ratio = valid / total
        has_enough = len(citations) >= 1

        # Confidence: weighted by citation validity and presence
        base = 0.5 if has_enough else 0.3
        confidence = base + (0.5 * citation_ratio)
        return round(min(1.0, confidence), 2)

