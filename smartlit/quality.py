"""Quality assessment for AI-extracted knowledge (Task 25).

Provides automated quality scoring (0-100) for ExtractedKnowledge results,
flagging low-quality outputs for human review.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from prompts.extraction_schemas import ExtractedKnowledge

logger = logging.getLogger(__name__)

# Scoring weights (must sum to 100)
_WEIGHT_ABSTRACT = 20
_WEIGHT_FINDINGS = 25
_WEIGHT_METHOD = 15
_WEIGHT_CITATIONS = 15
_WEIGHT_COMPLETENESS = 15
_WEIGHT_RELEVANCE = 10

# Thresholds
MIN_ABSTRACT_LENGTH = 50       # characters
MIN_FINDINGS_COUNT = 1
LOW_QUALITY_THRESHOLD = 50     # score below this flags for review


@dataclass
class QualityReport:
    """Detailed quality assessment report for a single extraction."""

    score: int = 0                          # 0-100 overall score
    abstract_score: int = 0                 # 0-20
    findings_score: int = 0                 # 0-25
    method_score: int = 0                   # 0-15
    citation_score: int = 0                 # 0-15
    completeness_score: int = 0             # 0-15
    relevance_score: int = 0                # 0-10
    issues: list[str] = field(default_factory=list)
    needs_review: bool = False
    suggestions: list[str] = field(default_factory=list)
    citation_verification: dict[str, Any] = field(default_factory=lambda: {"valid_count": 0, "invalid_count": 0, "invalid_list": []})

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "abstract_score": self.abstract_score,
            "findings_score": self.findings_score,
            "method_score": self.method_score,
            "citation_score": self.citation_score,
            "completeness_score": self.completeness_score,
            "relevance_score": self.relevance_score,
            "issues": self.issues,
            "needs_review": self.needs_review,
            "suggestions": self.suggestions,
            "citation_verification": self.citation_verification,
        }


class QualityAssessor:
    """Evaluate the quality of AI-extracted knowledge."""

    def assess(
        self,
        knowledge: ExtractedKnowledge,
        source_citations: list[str] | None = None,
    ) -> QualityReport:
        """Score an ExtractedKnowledge result and return a QualityReport.

        Parameters
        ----------
        knowledge:
            The AI extraction result to evaluate.
        source_citations:
            Citation numbers found in the source document, for cross-validation.
        """
        report = QualityReport()

        report.abstract_score = self._score_abstract(knowledge, report)
        report.findings_score = self._score_findings(knowledge, report)
        report.method_score = self._score_methodology(knowledge, report)
        report.citation_score = self._score_citations(knowledge, source_citations, report)
        report.completeness_score = self._score_completeness(knowledge, report)
        report.relevance_score = self._score_relevance(knowledge, report)

        report.score = (
            report.abstract_score
            + report.findings_score
            + report.method_score
            + report.citation_score
            + report.completeness_score
            + report.relevance_score
        )
        report.needs_review = report.score < LOW_QUALITY_THRESHOLD

        if report.needs_review:
            logger.warning(
                "Low quality score (%d/100) for '%s'. Issues: %s",
                report.score, knowledge.title, "; ".join(report.issues),
            )
        else:
            logger.info("Quality score: %d/100 for '%s'", report.score, knowledge.title)

        return report

    # --- Individual scoring dimensions ---

    def _score_abstract(self, knowledge: ExtractedKnowledge, report: QualityReport) -> int:
        """Score abstract/summary quality (0-20)."""
        abstract = knowledge.abstract_zh or ""
        if not abstract:
            report.issues.append("Missing Chinese abstract (abstract_zh is empty)")
            report.suggestions.append("缺少中文摘要，建议补充摘要内容")
            return 0
        if len(abstract) < MIN_ABSTRACT_LENGTH:
            report.issues.append(
                f"Abstract too short ({len(abstract)} chars < {MIN_ABSTRACT_LENGTH})"
            )
            report.suggestions.append(f"摘要过短（当前 {len(abstract)} 字符，建议 >= {MIN_ABSTRACT_LENGTH}），建议补充摘要")
            return max(5, int(_WEIGHT_ABSTRACT * len(abstract) / MIN_ABSTRACT_LENGTH))
        return _WEIGHT_ABSTRACT

    def _score_findings(self, knowledge: ExtractedKnowledge, report: QualityReport) -> int:
        """Score key findings quality (0-25)."""
        findings = knowledge.key_findings
        if not findings:
            report.issues.append("No key findings extracted (possible extraction failure)")
            report.suggestions.append("未提取到关键发现，建议检查提取结果或重新提取")
            return 0
        score = min(_WEIGHT_FINDINGS, len(findings) * 8)  # ~3 findings for full score
        # Penalize findings with empty evidence
        empty_evidence = sum(1 for f in findings if not f.evidence.strip())
        if empty_evidence:
            penalty = min(score, empty_evidence * 5)
            report.issues.append(f"{empty_evidence} finding(s) missing evidence")
            report.suggestions.append(f"关键发现缺少证据支撑（{empty_evidence} 项），建议补充引用")
            score -= penalty
        return max(0, score)

    def _score_methodology(self, knowledge: ExtractedKnowledge, report: QualityReport) -> int:
        """Score methodology description (0-15)."""
        method = knowledge.methodology or ""
        if not method:
            report.issues.append("Missing methodology description")
            report.suggestions.append("缺少研究方法描述，建议补充方法论章节")
            return 0
        if len(method) < 20:
            report.issues.append("Methodology description too brief")
            report.suggestions.append("研究方法描述过于简短，建议补充详细方法论")
            return 5
        return _WEIGHT_METHOD

    def _score_citations(
        self,
        knowledge: ExtractedKnowledge,
        source_citations: list[str] | None,
        report: QualityReport,
    ) -> int:
        """Score citation accuracy (0-15).

        When source_citations are provided, cross-validates AI citations against them.
        Otherwise, checks that citations are at least present.
        """
        all_cite_nums = []
        for f in knowledge.key_findings:
            all_cite_nums.extend(f.citations)

        if not all_cite_nums:
            # No citations at all — could be okay for some papers
            report.issues.append("No citations in key findings")
            report.suggestions.append("关键发现中无引用，建议添加引用支撑")
            return 5  # partial credit

        if source_citations is None:
            # Can't cross-validate, just check presence
            return _WEIGHT_CITATIONS

        # Cross-validate
        source_set = set(str(c) for c in source_citations)
        invalid = [c for c in all_cite_nums if str(c) not in source_set]
        report.citation_verification = {
            "valid_count": len(all_cite_nums) - len(invalid),
            "invalid_count": len(invalid),
            "invalid_list": invalid[:10],
        }
        if invalid:
            ratio = 1 - len(invalid) / len(all_cite_nums)
            score = int(_WEIGHT_CITATIONS * ratio)
            report.issues.append(
                f"{len(invalid)} citation(s) not found in source: {invalid[:5]}"
            )
            return score
        return _WEIGHT_CITATIONS

    def _score_completeness(self, knowledge: ExtractedKnowledge, report: QualityReport) -> int:
        """Score structural completeness (0-15)."""
        score = _WEIGHT_COMPLETENESS
        missing = []

        if not knowledge.title or knowledge.title.strip().lower() in ("", "unknown", "untitled"):
            missing.append("title")
            score -= 5
        if not knowledge.authors:
            missing.append("authors")
            score -= 3
        if not knowledge.year:
            missing.append("year")
            score -= 2
        if not knowledge.keywords:
            missing.append("keywords")
            score -= 2
        if not knowledge.limitations:
            # Less critical — many papers don't list limitations explicitly
            score -= 1

        if missing:
            report.issues.append(f"Missing fields: {', '.join(missing)}")
        return max(0, score)

    def _score_relevance(self, knowledge: ExtractedKnowledge, report: QualityReport) -> int:
        """Score relevance confidence (0-10)."""
        rel = knowledge.relevance_score
        if rel <= 0:
            report.issues.append("Relevance score is 0 (model uncertain)")
            report.suggestions.append("相关性评分为 0，建议检查提取内容是否与原文匹配")
            return 0
        return int(_WEIGHT_RELEVANCE * min(rel, 1.0))
