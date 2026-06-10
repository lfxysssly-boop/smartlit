"""Tests for P1.7: Quality scoring suggestions + citation verification."""
from __future__ import annotations

from types import SimpleNamespace

from smartlit.quality import QualityAssessor, QualityReport


def _make_knowledge(**kwargs):
    """Create a minimal ExtractedKnowledge-like object."""
    defaults = {
        "title": "Test Paper",
        "authors": ["Author A"],
        "year": 2024,
        "abstract_zh": "这是一段足够长的中文摘要用于测试质量评分系统是否能够正确识别合格的摘要长度并给出相应的分数。摘要需要超过五十个字符才能被认为是合格的。",
        "key_findings": [
            SimpleNamespace(evidence="Some evidence with proper citations", citations=["1", "2"]),
        ],
        "methodology": "本研究采用随机对照实验方法，通过对比实验组和对照组来验证假设。",
        "keywords": ["test"],
        "limitations": "样本量有限",
        "relevance_score": 0.8,
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


class TestQualityReportFields:
    def test_has_suggestions_field(self) -> None:
        report = QualityReport()
        assert hasattr(report, "suggestions")
        assert report.suggestions == []

    def test_has_citation_verification_field(self) -> None:
        report = QualityReport()
        assert hasattr(report, "citation_verification")
        assert report.citation_verification["valid_count"] == 0

    def test_to_dict_includes_suggestions(self) -> None:
        report = QualityReport()
        report.suggestions = ["test suggestion"]
        d = report.to_dict()
        assert "suggestions" in d

    def test_to_dict_includes_citation_verification(self) -> None:
        report = QualityReport()
        d = report.to_dict()
        assert "citation_verification" in d


class TestSuggestionsGeneration:
    def test_no_abstract_suggestion(self) -> None:
        assessor = QualityAssessor()
        k = _make_knowledge(abstract_zh="")
        report = assessor.assess(k)
        assert any("摘要" in s for s in report.suggestions)

    def test_short_abstract_suggestion(self) -> None:
        assessor = QualityAssessor()
        k = _make_knowledge(abstract_zh="太短")
        report = assessor.assess(k)
        assert any("摘要" in s for s in report.suggestions)

    def test_no_findings_suggestion(self) -> None:
        assessor = QualityAssessor()
        k = _make_knowledge(key_findings=[])
        report = assessor.assess(k)
        assert any("关键发现" in s for s in report.suggestions)

    def test_no_methodology_suggestion(self) -> None:
        assessor = QualityAssessor()
        k = _make_knowledge(methodology="")
        report = assessor.assess(k)
        assert any("方法" in s for s in report.suggestions)

    def test_no_citations_suggestion(self) -> None:
        assessor = QualityAssessor()
        k = _make_knowledge(key_findings=[
            SimpleNamespace(evidence="Some evidence", citations=[]),
        ])
        report = assessor.assess(k)
        assert any("引用" in s for s in report.suggestions)

    def test_good_quality_no_suggestions(self) -> None:
        assessor = QualityAssessor()
        k = _make_knowledge()
        report = assessor.assess(k)
        assert len(report.suggestions) == 0


class TestCitationVerification:
    def test_valid_citations(self) -> None:
        assessor = QualityAssessor()
        k = _make_knowledge()
        report = assessor.assess(k, source_citations=["1", "2", "3"])
        assert report.citation_verification["invalid_count"] == 0
        assert report.citation_verification["valid_count"] == 2

    def test_invalid_citations(self) -> None:
        assessor = QualityAssessor()
        k = _make_knowledge(key_findings=[
            SimpleNamespace(evidence="Evidence", citations=["1", "99"]),
        ])
        report = assessor.assess(k, source_citations=["1", "2", "3"])
        assert report.citation_verification["invalid_count"] == 1
        assert "99" in report.citation_verification["invalid_list"]

    def test_no_source_citations(self) -> None:
        assessor = QualityAssessor()
        k = _make_knowledge()
        report = assessor.assess(k, source_citations=None)
        assert report.citation_verification["valid_count"] == 0
