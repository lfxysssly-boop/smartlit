"""AI-powered document classification for SmartLit (Phase 4 T4.2).

Provides LLM-based, rule-based, and ensemble classification of academic papers
into discipline categories. Reuses ai_engine.detect_discipline() for rule path.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from smartlit.ai_engine import detect_discipline
from smartlit.config import ClassifierConfig
from smartlit.model_fallback import ModelFallbackChain, ModelFallbackError
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.classifier")

# Optional runtime dependencies
try:
    import instructor
    from litellm import completion as litellm_completion

    _DEPS_AVAILABLE = True
except ImportError:
    instructor = None
    litellm_completion = None
    _DEPS_AVAILABLE = False


@dataclass
class ClassificationResult:
    """Result of document classification (Phase 3 T3.1 enhanced)."""

    category: str
    confidence: float
    method: str  # "llm", "rule", "ensemble"
    details: str = ""
    research_tags: list = None  # 研究方向标签
    archive_folder: str = ""    # 用户归档路径

    def __post_init__(self):
        if self.research_tags is None:
            self.research_tags = []

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "confidence": self.confidence,
            "method": self.method,
            "details": self.details,
            "research_tags": self.research_tags,
            "archive_folder": self.archive_folder,
        }


# LLM classification prompt
_CLASSIFY_SYSTEM_PROMPT = """You are an academic discipline classifier. Given information about an academic paper, classify it into exactly one of these categories:

{categories}

Also extract 3-5 research direction tags (short phrases describing the paper's research area/methodology).

Respond with JSON: {{"category": "<one of the listed categories>", "confidence": <0.0-1.0>, "reason": "<brief explanation>", "research_tags": ["tag1", "tag2", "tag3"]}}
"""

_CLASSIFY_USER_TEMPLATE = """Classify this academic paper:

Title: {title}
Authors: {authors}
Year: {year}
Abstract: {abstract}
Keywords: {keywords}
"""


class DocumentClassifier:
    """Classify academic documents into discipline categories.

    Supports three classification methods:
    - LLM: Uses an LLM to classify based on paper metadata/content
    - Rule: Reuses ai_engine.detect_discipline() keyword matching
    - Ensemble: Combines LLM + rule with confidence weighting
    """

    def __init__(
        self,
        config: ClassifierConfig | None = None,
        model: str = "gpt-4o-mini",
        api_base: str | None = None,
        api_key_env: str = "OPENAI_API_KEY",
        temperature: float = 0.1,
    ) -> None:
        self.config = config or ClassifierConfig()
        self.model = model
        self.api_base = api_base
        self.api_key_env = api_key_env
        self.temperature = temperature
        # Phase 5: Model fallback chain
        self.fallback_chain: ModelFallbackChain | None = None

    def classify(
        self,
        title: str | None = None,
        authors: list[str] | None = None,
        year: int | None = None,
        abstract: str | None = None,
        keywords: list[str] | None = None,
        file_path: str | Path | None = None,
        content: str | None = None,
    ) -> ClassificationResult:
        """Classify a document using the configured method."""
        if not self.config.enabled:
            return ClassificationResult(
                category="other", confidence=0.0, method="disabled",
                details="Classifier is disabled",
            )

        # Build metadata dict for rule-based detection
        metadata: dict[str, Any] = {}
        if title:
            metadata["title"] = title
        if authors:
            metadata["authors"] = ", ".join(authors)
        if year:
            metadata["year"] = year
        if keywords:
            metadata["keywords"] = ", ".join(keywords)

        result: ClassificationResult | None = None

        if self.config.use_llm and self.config.fallback_to_rules:
            result = self._classify_ensemble(
                title, authors, year, abstract, keywords, file_path, metadata
            )
        elif self.config.use_llm:
            result = self._classify_llm(title, authors, year, abstract, keywords, metadata)
        else:
            result = self._classify_rules(file_path, title, metadata)

        # Validate against allowed categories
        if result.category not in self.config.categories:
            result.category = "other"
            result.details += " (not in allowed categories, mapped to 'other')"

        logger.info(
            "Classification: category=%s, confidence=%.2f, method=%s",
            result.category, result.confidence, result.method,
        )
        return result

    def _classify_rules(
        self,
        file_path: str | Path | None = None,
        title: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ClassificationResult:
        """Rule-based classification using keyword matching."""
        detected = detect_discipline(
            file_path=file_path, title=title, metadata=metadata
        )
        if detected:
            return ClassificationResult(
                category=detected, confidence=0.6, method="rule",
                details="Matched by keyword pattern",
            )
        return ClassificationResult(
            category="other", confidence=0.0, method="rule",
            details="No keyword match found",
        )

    def _classify_llm(
        self,
        title: str | None = None,
        authors: list[str] | None = None,
        year: int | None = None,
        abstract: str | None = None,
        keywords: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ClassificationResult:
        """LLM-based classification."""
        if not _DEPS_AVAILABLE:
            logger.warning("LLM deps not available, falling back to rules")
            return self._classify_rules(file_path=None, title=title, metadata=metadata)

        api_key = os.environ.get(self.api_key_env)
        if not api_key:
            logger.warning("API key not set, falling back to rules")
            return self._classify_rules(file_path=None, title=title, metadata=metadata)

        try:
            system_msg = _CLASSIFY_SYSTEM_PROMPT.format(
                categories=", ".join(self.config.categories)
            )
            user_msg = _CLASSIFY_USER_TEMPLATE.format(
                title=title or "Unknown",
                authors=", ".join(authors) if authors else "Unknown",
                year=year or "Unknown",
                abstract=abstract or "Not available",
                keywords=", ".join(keywords) if keywords else "None",
            )

            from pydantic import BaseModel as _BM, Field as _F

            class _ClassificationResponse(_BM):
                category: str
                confidence: float = _F(ge=0.0, le=1.0)
                reason: str = ""
                research_tags: list[str] = _F(default_factory=list)

            # Phase 5: Use fallback chain if configured
            if self.fallback_chain:
                def _classify_call(model, system_prompt, user_prompt, response_model, timeout):
                    client = instructor.from_litellm(litellm_completion)
                    kwargs = {
                        "model": model,
                        "max_retries": 2,
                        "temperature": self.temperature,
                        "timeout": timeout,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "response_model": response_model,
                    }
                    if self.api_base:
                        kwargs["api_base"] = self.api_base
                    return client.chat.completions.create(**kwargs)

                self.fallback_chain.call_fn = _classify_call
                resp: _ClassificationResponse = self.fallback_chain.call(
                    system_msg, user_msg, _ClassificationResponse
                )
            else:
                client = instructor.from_litellm(litellm_completion)
                kwargs: dict[str, Any] = {
                    "model": self.model,
                    "max_retries": 2,
                    "temperature": self.temperature,
                    "timeout": 30,
                    "messages": [
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": user_msg},
                    ],
                    "response_model": _ClassificationResponse,
                }
                if self.api_base:
                    kwargs["api_base"] = self.api_base
                resp: _ClassificationResponse = client.chat.completions.create(**kwargs)
            return ClassificationResult(
                category=resp.category,
                confidence=resp.confidence,
                method="llm",
                details=resp.reason,
                research_tags=list(resp.research_tags) if resp.research_tags else [],
            )
        except Exception as e:
            logger.warning("LLM classification failed: %s, falling back to rules", e)
            return self._classify_rules(file_path=None, title=title, metadata=metadata)

    def _classify_ensemble(
        self,
        title: str | None,
        authors: list[str] | None,
        year: int | None,
        abstract: str | None,
        keywords: list[str] | None,
        file_path: str | Path | None,
        metadata: dict[str, Any] | None,
    ) -> ClassificationResult:
        """Ensemble classification: LLM + rules with confidence weighting."""
        rule_result = self._classify_rules(file_path, title, metadata)
        llm_result = self._classify_llm(title, authors, year, abstract, keywords, metadata)

        # If LLM failed (detected by method), use rule result
        if llm_result.method != "llm":
            return rule_result

        # If both agree, boost confidence
        if llm_result.category == rule_result.category:
            combined_confidence = min(1.0, (llm_result.confidence + rule_result.confidence) / 2 + 0.1)
            return ClassificationResult(
                category=llm_result.category,
                confidence=combined_confidence,
                method="ensemble",
                details=f"LLM and rules agree. LLM: {llm_result.details}",
            )

        # If LLM confidence is high enough, prefer LLM
        if llm_result.confidence >= self.config.confidence_threshold:
            return ClassificationResult(
                category=llm_result.category,
                confidence=llm_result.confidence,
                method="ensemble",
                details=f"LLM preferred (confidence {llm_result.confidence:.2f}). {llm_result.details}",
            )

        # Otherwise prefer rule (more deterministic)
        return ClassificationResult(
            category=rule_result.category,
            confidence=max(rule_result.confidence, 0.5),
            method="ensemble",
            details=f"Rules preferred over low-confidence LLM. Rule: {rule_result.details}",
        )

    def classify_with_tags(
        self,
        title: str | None = None,
        authors: list[str] | None = None,
        year: int | None = None,
        abstract: str | None = None,
        keywords: list[str] | None = None,
        file_path: str | Path | None = None,
        content: str | None = None,
    ) -> ClassificationResult:
        """Classify a document and extract research direction tags + archive folder."""
        result = self.classify(
            title=title, authors=authors, year=year,
            abstract=abstract, keywords=keywords,
            file_path=file_path, content=content,
        )

        # If LLM did not return tags, try rule-based tag extraction
        if not result.research_tags and (abstract or keywords):
            result.research_tags = self._extract_tags_from_keywords(
                keywords=keywords, abstract=abstract, title=title,
            )

        # Limit tags to max_research_tags
        if len(result.research_tags) > self.config.max_research_tags:
            result.research_tags = result.research_tags[:self.config.max_research_tags]

        # Apply archive rules
        result.archive_folder = self._apply_archive_rules(
            title=title, keywords=keywords, abstract=abstract,
            category=result.category,
        )

        logger.info(
            "classify_with_tags: category=%s, tags=%s, archive=%s",
            result.category, result.research_tags, result.archive_folder,
        )
        return result

    def _extract_tags_from_keywords(
        self,
        keywords: list[str] | None = None,
        abstract: str | None = None,
        title: str | None = None,
    ) -> list[str]:
        """Extract research tags from keywords/abstract using simple heuristics."""
        tags: list[str] = []
        if keywords:
            tags.extend(keywords[:self.config.max_research_tags])
        if len(tags) < self.config.max_research_tags and abstract:
            # Simple heuristic: extract capitalized phrases from abstract
            import re
            phrases = re.findall(r'[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+', abstract or "")
            for p in phrases:
                if p not in tags and len(tags) < self.config.max_research_tags:
                    tags.append(p)
        return tags

    def _apply_archive_rules(
        self,
        title: str | None = None,
        keywords: list[str] | None = None,
        abstract: str | None = None,
        category: str = "other",
    ) -> str:
        """Determine archive folder based on user-defined rules."""
        for rule in self.config.archive_rules:
            pattern = rule.get("pattern", "").lower()
            folder = rule.get("folder", "")
            if not pattern or not folder:
                continue
            # Match against title, keywords, abstract
            searchable = " ".join(filter(None, [
                title,
                " ".join(keywords) if keywords else "",
                abstract[:200] if abstract else "",
            ])).lower()
            if pattern in searchable:
                logger.info("Archive rule matched: '%s' -> '%s'", pattern, folder)
                return folder
        return self.config.default_archive_folder

    @staticmethod
    def _fuzzy_match(text1: str, text2: str) -> float:
        """Compute Jaccard similarity between two strings (word-level)."""
        if not text1 or not text2:
            return 0.0
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        if not words1 or not words2:
            return 0.0
        intersection = words1 & words2
        union = words1 | words2
        return len(intersection) / len(union) if union else 0.0

    def fuzzy_classify(
        self,
        title: str,
        existing_records: list,
        similarity_threshold: float = 0.3,
    ) -> ClassificationResult | None:
        """Try to classify based on similarity to already-classified records.

        Uses Jaccard word-level similarity on titles.
        Returns None if no sufficiently similar record is found.
        """
        best_score = 0.0
        best_record = None
        for rec in existing_records:
            if not rec.category or not rec.title:
                continue
            score = self._fuzzy_match(title, rec.title)
            if score > best_score:
                best_score = score
                best_record = rec

        if best_record and best_score >= similarity_threshold:
            return ClassificationResult(
                category=best_record.category,
                confidence=best_score,
                method="fuzzy",
                details=f"Fuzzy matched to '{best_record.title}' (score={best_score:.2f})",
                research_tags=list(best_record.research_tags) if hasattr(best_record, 'research_tags') else [],
            )
        return None

    def batch_classify(
        self,
        records: list,
        force: bool = False,
        progress_callback=None,
    ) -> list[ClassificationResult]:
        """Batch classify a list of LiteratureRecord objects.

        Args:
            records: List of LiteratureRecord to classify.
            force: If True, reclassify even if already classified.
            progress_callback: Optional callback(current, total) for progress.

        Returns:
            List of ClassificationResult (one per record).
        """
        results: list[ClassificationResult] = []
        total = len(records)
        for i, record in enumerate(records):
            if not force and record.category:
                # Already classified, skip
                results.append(ClassificationResult(
                    category=record.category,
                    confidence=record.classification_confidence or 0.0,
                    method=record.classification_method or "skipped",
                    details="Already classified",
                ))
                continue

            result = self.classify_with_tags(
                title=record.title,
                authors=record.authors,
                year=record.year,
            )
            results.append(result)

            if progress_callback:
                progress_callback(i + 1, total)

        return results
