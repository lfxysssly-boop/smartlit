"""RAG Question-Answering engine for SmartLit (Phase 3 P3.4, upgraded P0-10).

Four-layer Self-RAG anti-hallucination:
  1. Retrieval Decision — is the question relevant to the literature KB?
  2. Retrieval + Relevance — fetch + filter relevant fragments from ChromaDB
  3. Fact Verification — LLM checks each claim against cited sources
  4. Usefulness Check — does the answer actually address the question?
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from smartlit.citations import citation_check, match_evidence
from smartlit.config import SmartLitConfig
from smartlit.llm_utils import call_llm
from smartlit.utils.logger import setup_logger
from smartlit.vector_store import VectorStore

logger = setup_logger("smartlit.rag_engine")

# --- Prompt templates (Chinese academic) ---
_RAG_PROMPT_ZH = """你是 SmartLit 学术文献分析助手。请根据以下检索到的文献片段回答用户问题。

检索结果:
{sources}

用户问题: {question}

要求:
1. 仅基于提供的文献内容回答，不得编造信息
2. 每个论断后仅可使用以下确实存在的来源编号：{indices}。不可使用其他编号。
3. 如果文献信息不足，请明确说明未找到相关信息
4. 能直接回答时请逐字引用原文，不要翻译该引文；紧接真实来源编号。
"""

_RAG_PROMPT_EN = """You are SmartLit academic literature analysis assistant. Answer the user question based on the retrieved literature fragments below.

Retrieved results:
{sources}

User question: {question}

Requirements:
1. Only answer based on provided literature, do not fabricate information
2. Cite only the following source numbers after each finding: {indices}. Never use any other number.
3. If literature is insufficient, clearly state no relevant info found
4. Prefer one exact relevant sentence with its citation. Keep quotations in the original language.
"""

# --- Fact verification prompt ---
_FACT_VERIFY_PROMPT_ZH = """你是一名学术评审。请验证以下回答中的每个论断是否被提供的文献来源支持。

回答:
{answer}

文献来源:
{sources}

请逐一检查回答中的每个标注了来源编号（如[1]、[2]等）的论断，判断：
1. 该论断是否在对应的文献来源中出现
2. 是否有任何论断没有来源支持（编造）
3. 是否有任何来源编号指向不存在的文献

逐字引用每个编号来源对应的原文作为证据，不能只重复编号。
以JSON格式输出：{{"verified": true/false, "hallucination_count": 0, "issues": [], "evidence": [{{"source": 1, "quote": "逐字原文"}}]}}
"""

_FACT_VERIFY_PROMPT_EN = """You are an academic reviewer. Verify whether each claim in the answer below is supported by the provided sources.

Answer:
{answer}

Sources:
{sources}

For each claim with a source number reference (e.g. [1], [2]), check:
1. Whether the claim is actually present in the cited source
2. Whether any claims lack source support (hallucination)
3. Whether any source numbers reference non-existent sources

For every cited source, include an exact quote supporting the claim. A source number alone is not evidence.
Output as JSON: {{"verified": true/false, "hallucination_count": 0, "issues": [], "evidence": [{{"source": 1, "quote": "verbatim text"}}]}}
"""

# --- Domain keywords for retrieval decision ---
_ACADEMIC_KEYWORDS_ZH = {
    "研究", "论文", "文献", "实验", "方法", "算法", "模型", "分析",
    "对比", "综述", "理论", "应用", "系统", "技术", "方案", "框架",
    "数据", "结果", "结论", "方法", "实验", "调查", "评估", "性能",
    "优化", "设计", "实现", "机制", "影响", "因素", "特征", "趋势",
}

_ACADEMIC_KEYWORDS_EN = {
    "research", "paper", "study", "experiment", "method", "algorithm",
    "model", "analysis", "compare", "survey", "theory", "application",
    "system", "technique", "approach", "framework", "data", "result",
    "conclusion", "evaluation", "performance", "optimization", "design",
    "implementation", "mechanism", "impact", "factor", "feature",
}


class RAGEngine:
    """RAG question-answering engine backed by ChromaDB + LiteLLM.

    Four-layer Self-RAG architecture:
      Layer 1 — Retrieval Decision (is the question on-topic?)
      Layer 2 — Retrieval + Relevance filtering
      Layer 3 — Generation + Fact verification
      Layer 4 — Usefulness check
    """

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
        scope: str = "all",
        top_k: int = 5,
        include_sources: bool = True,
        language: str = "zh",
        generate: bool = True,
    ) -> dict[str, Any]:
        """Execute a RAG query with four-layer Self-RAG anti-hallucination.

        Returns dict with keys:
            query_id, answer, confidence, layers, sources, model, tokens_used
        """
        query_id = str(uuid.uuid4())[:8]
        retrieval_mode = getattr(self.vector_store, "retrieval_mode", "unknown")

        # ------------------------------------------------------------------
        # Layer 1: Retrieval Decision
        # ------------------------------------------------------------------
        decision = self._retrieval_decision(question, language)
        if not decision["should_retrieve"]:
            msg_zh = ("问题不在当前文献知识库的覆盖范围内。"
                      "请提出与已索引文献相关的问题（如研究方法、实验结果、理论分析等）。")
            msg_en = ("The question is outside the scope of the current literature knowledge base. "
                      "Please ask questions related to indexed literature.")
            return {
                "query_id": query_id,
                "mode": "no_results",
                "retrieval_mode": retrieval_mode,
                "answer": msg_zh if language == "zh" else msg_en,
                "confidence": 0.0,
                "layers": {"retrieval_decision": decision},
                "sources": [],
                "model": "none",
                "tokens_used": 0,
            }

        # ------------------------------------------------------------------
        # Layer 2: Retrieval + Relevance verification
        # ------------------------------------------------------------------
        results = self.vector_store.query(query_text=question, top_k=top_k, scope=scope)

        if not results:
            return {
                "query_id": query_id,
                "mode": "no_results",
                "retrieval_mode": retrieval_mode,
                "answer": "未在知识库中找到与问题相关的文献内容。请先处理并索引相关文献。",
                "confidence": 0.0,
                "layers": {"retrieval_decision": decision, "relevance": {"found": False}},
                "sources": [],
                "model": "none",
                "tokens_used": 0,
            }

        # Relevance filtering — drop results with very high distance
        results = self._filter_relevant(
            results, threshold=0.65 if retrieval_mode == "semantic" else 0.85
        )
        if not results:
            return {
                "query_id": query_id,
                "mode": "no_results",
                "retrieval_mode": retrieval_mode,
                "answer": "检索到的文献内容与问题相关性不足，请尝试更精确的提问。",
                "confidence": 0.0,
                "layers": {"retrieval_decision": decision, "relevance": {"found": False, "filtered": True}},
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
            title = meta.get("title") or f"Source {i}"
            distance = r.get("distance", 0.0) or 0.0
            relevance = max(0.0, min(1.0, 1.0 - distance))
            pages = meta.get("pages", 0)

            page = meta.get("page")
            page_ref = f" (p. {page})" if page else ""
            sources_text_parts.append(f"[{i}] {title}{page_ref}\n{doc}")
            source_items.append({
                "index": i,
                "title": title,
                "excerpt": doc[:500],
                "page": page,
                "file_id": meta.get("file_id", r.get("id", "")),
                "kind": meta.get("kind", "metadata"),
                "relevance": round(relevance, 3),
                "pages": pages,
                "id": r.get("id", ""),
            })

        sources_text = "\n\n".join(sources_text_parts)

        # ------------------------------------------------------------------
        # Layer 3: Generation + Fact Verification
        # ------------------------------------------------------------------
        prompt_tpl = _RAG_PROMPT_ZH if language == "zh" else _RAG_PROMPT_EN
        prompt = prompt_tpl.format(
            sources=sources_text, question=question,
            indices=" ".join(f"[{source['index']}]" for source in source_items),
        )

        def evidence_only(status, reason, model="none", usage=0, rejected_check=None):
            if status == "rejected":
                message = (
                    "拟答未能通过出处核对，已保留原始文献片段。" if language == "zh"
                    else "The draft did not pass the source check. Original excerpts are available."
                )
            else:
                message = (
                    "仅展示检索到的文献片段，未生成或核验回答。" if language == "zh"
                    else "Retrieved excerpts only. No answer was generated or verified."
                )
            result = {
                "query_id": query_id,
                "mode": "retrieval_only",
                "retrieval_mode": retrieval_mode,
                "answer": message,
                "confidence": 0.0,
                "citation_check": citation_check("", 0, enabled=False),
                "generation": {
                    "status": status, "reason": reason, "model": model, "tokens_used": usage,
                },
                "layers": {
                    "retrieval_decision": decision,
                    "relevance": {"found": True, "result_count": len(results)},
                    "fact_verification": {"verified": False, "note": reason},
                },
                "model": "none",
                "tokens_used": 0,
            }
            if rejected_check is not None:
                result["generation"]["draft_citation_check"] = rejected_check
            if include_sources:
                result["sources"] = source_items
            return result

        if not generate:
            return evidence_only("not_requested", "not_run")
        answer, model_used, tokens_used = self._call_llm(prompt)
        if not answer or model_used == "none":
            return evidence_only("unavailable", "generation_unavailable", model_used, tokens_used)

        references = citation_check(answer, len(results))
        snippets = {
            source["index"]: source["excerpt"]
            for source in source_items if source["kind"] != "metadata"
        }
        # An exact quotation can be traced without trusting a model's own verdict.
        # Strip bracket markers only after classifying them; invalid markers are not repaired.
        quote = " ".join(re.sub(r"\s*\[[0-9]+\]", "", answer).split()).strip('\"“”')
        matching = [
            index for index, text in snippets.items()
            if len(quote) >= 12 and quote in " ".join(text.split())
        ]
        exact = (
            len(matching) == 1
            and (references["status"] == "missing" or references["indices"] == matching)
            and references["status"] != "invalid"
        )
        if exact:
            index = matching[0]
            if references["status"] == "missing":
                answer = f"{answer} [{index}]"
                references = citation_check(answer, len(results))
            references["method"] = "exact_excerpt"
            fact_check = {
                "verified": True, "scope": "text_match_only",
                "note": "verbatim_excerpt_matched",
                "evidence": [{"source": index, "quote": quote}],
            }
        elif references["status"] != "valid":
            return evidence_only(
                "rejected", f"{references['status']}_citations", model_used, tokens_used, references,
            )
        else:
            fact_check = self._verify_facts(
                answer, sources_text, language, snippets, references["indices"],
            )
            if not fact_check.get("verified") or not fact_check.get("evidence"):
                return evidence_only(
                    "rejected", "evidence_not_verified", model_used, tokens_used, references,
                )
            # The reviewer and exact source quotes support displaying a draft;
            # they do not constitute an independent factual verification.
            fact_check.update(
                verified=False, scope="model_review_with_exact_quotes",
                model_review_passed=True, requires_human_review=True,
            )
            references["method"] = "reviewed_draft"
        citation_confidence = self._verify_citations(answer, len(results))

        # ------------------------------------------------------------------
        # Layer 4: Usefulness Check
        # ------------------------------------------------------------------
        usefulness = self._check_usefulness(question, answer, language)

        # ------------------------------------------------------------------
        # Combined confidence
        # ------------------------------------------------------------------
        confidence = self._compute_confidence(
            retrieval_decision=decision["confidence"],
            citation_confidence=citation_confidence,
            fact_verified=fact_check.get("verified", False),
            usefulness=usefulness["score"],
        )

        layers = {
            "retrieval_decision": decision,
            "relevance": {"found": True, "result_count": len(results)},
            "fact_verification": fact_check,
            "usefulness": usefulness,
        }

        result: dict[str, Any] = {
            "query_id": query_id,
            "mode": "generated",
            "retrieval_mode": retrieval_mode,
            "answer": answer,
            "confidence": confidence,
            "citation_check": references,
            "generation": {"status": "completed", "model": model_used, "tokens_used": tokens_used},
            "layers": layers,
            "model": model_used,
            "tokens_used": tokens_used,
        }
        if include_sources:
            result["sources"] = source_items

        return result

    # ------------------------------------------------------------------
    # Layer 1: Retrieval Decision
    # ------------------------------------------------------------------

    @staticmethod
    def _retrieval_decision(question: str, language: str = "zh") -> dict[str, Any]:
        """Decide whether retrieval is needed based on question content.

        Uses lightweight keyword matching — no LLM call.
        Returns dict with ``should_retrieve`` bool and ``confidence`` float.
        """
        if not question or not question.strip():
            return {"should_retrieve": False, "confidence": 0.0, "reason": "empty_question"}

        q = question.lower().strip()
        keywords = _ACADEMIC_KEYWORDS_ZH if language == "zh" else _ACADEMIC_KEYWORDS_EN

        # Count matching academic keywords
        matched = sum(1 for kw in keywords if kw in q)
        ratio = matched / max(len(q.split()), 1)

        if ratio > 0.15 or matched >= 2:
            return {"should_retrieve": True, "confidence": min(1.0, ratio * 2), "reason": "academic_keywords_found"}

        # Short/generic questions: still retrieve but flag lower confidence
        if len(q.split()) <= 3:
            return {"should_retrieve": True, "confidence": 0.4, "reason": "short_question"}

        # Default: allow retrieval with moderate confidence
        return {"should_retrieve": True, "confidence": 0.6, "reason": "default_allow"}

    # ------------------------------------------------------------------
    # Layer 2: Relevance filtering
    # ------------------------------------------------------------------

    @staticmethod
    def _filter_relevant(
        results: list[dict[str, Any]], threshold: float = 0.85
    ) -> list[dict[str, Any]]:
        """Filter out results whose distance exceeds *threshold*.

        ChromaDB distance: 0 = most similar, ~2 = very dissimilar.
        Default threshold 0.85 is permissive — only drops clearly irrelevant hits.
        """
        return [r for r in results if (r.get("distance") or 0.0) < threshold]

    # ------------------------------------------------------------------
    # Layer 3: Fact Verification
    # ------------------------------------------------------------------

    def _verify_facts(
        self, answer: str, sources_text: str, language: str = "zh",
        snippets: dict[int, str] | None = None, referenced: list[int] | None = None,
    ) -> dict[str, Any]:
        """Use LLM to verify answer claims against sources.

        Returns dict with ``verified`` bool, ``hallucination_count`` int, ``issues`` list.
        Falls back gracefully if the verification call fails.
        """
        if not answer or not sources_text:
            return {"verified": False, "hallucination_count": 1, "issues": ["Empty answer or sources"]}

        prompt_tpl = _FACT_VERIFY_PROMPT_ZH if language == "zh" else _FACT_VERIFY_PROMPT_EN
        prompt = prompt_tpl.format(answer=answer, sources=sources_text)

        try:
            result_text, _model, _tokens = call_llm(
                self.config, prompt, temperature=0.0, max_tokens=512
            )
            # Extract JSON from the response
            import json
            json_match = re.search(r"\{.*\}", result_text, re.DOTALL)
            if json_match:
                parsed = json.loads(json_match.group())
                evidence = match_evidence(
                    parsed.get("evidence"), snippets or {}, referenced or [],
                )
                return {
                    "verified": (
                        parsed.get("verified") is True
                        and type(parsed.get("hallucination_count")) is int
                        and parsed["hallucination_count"] == 0
                        and parsed.get("issues") == []
                        and bool(evidence)
                        and _model != "none"
                    ),
                    "hallucination_count": int(parsed.get("hallucination_count", 0)),
                    "issues": parsed.get("issues", []),
                    "evidence": evidence,
                    "note": "model_review_with_exact_quotes" if evidence else "source_quotes_not_verified",
                }
        except Exception:
            logger.debug("Fact verification LLM call failed", exc_info=True)

        # Citation syntax alone cannot verify a factual claim.
        return {
            "verified": False,
            "hallucination_count": None,
            "issues": ["Fact verification unavailable"],
            "note": "verification_unavailable",
        }

    # ------------------------------------------------------------------
    # Layer 4: Usefulness Check
    # ------------------------------------------------------------------

    @staticmethod
    def _check_usefulness(
        question: str, answer: str, language: str = "zh"
    ) -> dict[str, Any]:
        """Check if the answer actually addresses the question.

        Lightweight heuristic-based check — no LLM call.
        Returns dict with ``score`` (0.0-1.0) and ``issues`` list.
        """
        if not answer:
            return {"score": 0.0, "issues": ["empty_answer"]}

        issues: list[str] = []
        q = question.lower()
        a = answer.lower()

        # Check 1: Answer length
        if len(answer) < 20:
            issues.append("answer_too_short")
        elif len(answer) < 50:
            issues.append("answer_somewhat_short")

        # Check 2: Answer contains "no info" markers
        no_info_markers = ["未找到", "无法", "不能", "不知道", "没有信息",
                           "not found", "no information", "cannot", "unable"]
        if any(m in a for m in no_info_markers):
            issues.append("answer_claims_no_information")

        # Check 3: Answer shares keywords with question (relevance indicator)
        q_words = set(q.split())
        a_words = set(a.split())
        overlap = len(q_words & a_words)
        if overlap == 0 and len(q_words) > 3:
            issues.append("no_keyword_overlap_with_question")

        # Check 4: Answer has citations
        if not re.search(r"\[\d+\]", answer):
            issues.append("no_citations_in_answer")

        # Score: start at 1.0, deduct per issue
        score = 1.0
        for issue in issues:
            if issue == "answer_too_short":
                score -= 0.5
            elif issue == "answer_somewhat_short":
                score -= 0.2
            elif issue == "answer_claims_no_information":
                score -= 0.3
            elif issue == "no_keyword_overlap_with_question":
                score -= 0.2
            elif issue == "no_citations_in_answer":
                score -= 0.15

        return {"score": round(max(0.0, score), 2), "issues": issues}

    # ------------------------------------------------------------------
    # Confidence aggregation
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_confidence(
        retrieval_decision: float,
        citation_confidence: float,
        fact_verified: bool,
        usefulness: float,
    ) -> float:
        """Combine per-layer signals into a single confidence score (0.0-1.0)."""
        # Weighted average
        weights = {"retrieval": 0.15, "citation": 0.30, "fact": 0.35, "usefulness": 0.20}
        score = (
            weights["retrieval"] * retrieval_decision
            + weights["citation"] * citation_confidence
            + weights["fact"] * (1.0 if fact_verified else 0.0)
            + weights["usefulness"] * usefulness
        )
        return round(min(1.0, max(0.0, score)), 2)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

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

        citations = re.findall(r"\[([0-9]+)\]", answer)
        if not citations:
            return 0.3
        valid = sum(1 for value in citations if len(value) <= 9 and 1 <= int(value) <= num_sources)
        return round(0.5 + 0.5 * valid / len(citations), 2)
