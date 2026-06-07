"""Tests for Task 25: Quality feedback & evaluation system."""
import pytest
from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding
from smartlit.quality import QualityAssessor, QualityReport, LOW_QUALITY_THRESHOLD


def _make_knowledge(**overrides) -> ExtractedKnowledge:
    """Create a well-formed ExtractedKnowledge for testing."""
    defaults = {
        "title": "Deep Learning for Medical Imaging",
        "authors": ["Smith, J.", "Johnson, A."],
        "year": 2024,
        "doi": "10.1234/example",
        "abstract_zh": "本研究深入探讨了深度学习技术在医学影像分析中的广泛应用，通过大量严谨实验验证了所提模型的有效性，取得了显著的性能提升成果。",
        "key_findings": [
            KeyFinding(
                statement="CNN achieves 95% accuracy",
                evidence="Table 1 shows CNN accuracy 0.95",
                citations=[1, 2],
            ),
            KeyFinding(
                statement="Transfer learning improves results",
                evidence="Fig 3 comparison",
                citations=[3],
            ),
        ],
        "methodology": "We trained a CNN on 10,000 CT images with cross-validation.",
        "limitations": ["Small sample size"],
        "keywords": ["deep learning", "medical imaging", "CNN"],
        "relevance_score": 0.85,
    }
    defaults.update(overrides)
    return ExtractedKnowledge(**defaults)


@pytest.fixture
def assessor():
    return QualityAssessor()


class TestQualityScoring:
    """Test overall and per-dimension quality scoring."""

    def test_perfect_extraction_scores_high(self, assessor):
        """A complete, well-formed extraction should score near 100."""
        knowledge = _make_knowledge()
        report = assessor.assess(knowledge, source_citations=["1", "2", "3"])
        assert report.score >= 85
        assert not report.needs_review

    def test_score_range_0_to_100(self, assessor):
        """Score should always be in [0, 100]."""
        for _ in range(10):
            knowledge = _make_knowledge()
            report = assessor.assess(knowledge)
            assert 0 <= report.score <= 100


class TestAbstractScoring:
    """Test abstract quality dimension."""

    def test_missing_abstract_deducts(self, assessor):
        knowledge = _make_knowledge(abstract_zh="")
        report = assessor.assess(knowledge)
        assert report.abstract_score == 0
        assert any("abstract" in i.lower() or "abstract_zh" in i for i in report.issues)

    def test_short_abstract_partial_score(self, assessor):
        knowledge = _make_knowledge(abstract_zh="Short.")
        report = assessor.assess(knowledge)
        assert 0 < report.abstract_score < 20

    def test_good_abstract_full_score(self, assessor):
        knowledge = _make_knowledge(
            abstract_zh="A" * 100  # well above threshold
        )
        report = assessor.assess(knowledge)
        assert report.abstract_score == 20


class TestFindingsScoring:
    """Test key findings quality dimension."""

    def test_no_findings_scores_zero(self, assessor):
        knowledge = _make_knowledge(key_findings=[])
        report = assessor.assess(knowledge)
        assert report.findings_score == 0
        assert any("finding" in i.lower() for i in report.issues)

    def test_multiple_findings_higher_score(self, assessor):
        single = _make_knowledge(key_findings=[
            KeyFinding(statement="S1", evidence="E1", citations=[1])
        ])
        multi = _make_knowledge(key_findings=[
            KeyFinding(statement="S1", evidence="E1", citations=[1]),
            KeyFinding(statement="S2", evidence="E2", citations=[2]),
            KeyFinding(statement="S3", evidence="E3", citations=[3]),
        ])
        r1 = assessor.assess(single)
        r2 = assessor.assess(multi)
        assert r2.findings_score >= r1.findings_score

    def test_empty_evidence_penalized(self, assessor):
        knowledge = _make_knowledge(key_findings=[
            KeyFinding(statement="S1", evidence="", citations=[1]),
            KeyFinding(statement="S2", evidence="E2", citations=[2]),
        ])
        report = assessor.assess(knowledge)
        assert any("evidence" in i.lower() for i in report.issues)


class TestMethodologyScoring:
    """Test methodology quality dimension."""

    def test_missing_methodology(self, assessor):
        knowledge = _make_knowledge(methodology="")
        report = assessor.assess(knowledge)
        assert report.method_score == 0

    def test_brief_methodology_partial(self, assessor):
        knowledge = _make_knowledge(methodology="CNN used.")
        report = assessor.assess(knowledge)
        assert 0 < report.method_score < 15

    def test_good_methodology_full(self, assessor):
        knowledge = _make_knowledge()
        report = assessor.assess(knowledge)
        assert report.method_score == 15


class TestCitationScoring:
    """Test citation validation dimension."""

    def test_no_citations_partial_score(self, assessor):
        knowledge = _make_knowledge(key_findings=[
            KeyFinding(statement="S1", evidence="E1", citations=[])
        ])
        report = assessor.assess(knowledge)
        assert report.citation_score == 5  # partial

    def test_valid_citations_full_score(self, assessor):
        knowledge = _make_knowledge()
        report = assessor.assess(knowledge, source_citations=["1", "2", "3"])
        assert report.citation_score == 15

    def test_invalid_citations_penalized(self, assessor):
        knowledge = _make_knowledge(key_findings=[
            KeyFinding(statement="S1", evidence="E1", citations=[1, 99, 100]),
        ])
        report = assessor.assess(knowledge, source_citations=["1", "2", "3"])
        assert report.citation_score < 15
        assert any("citation" in i.lower() for i in report.issues)

    def test_no_source_citations_checks_presence_only(self, assessor):
        knowledge = _make_knowledge()
        report = assessor.assess(knowledge, source_citations=None)
        assert report.citation_score == 15


class TestCompletenessScoring:
    """Test structural completeness dimension."""

    def test_missing_title_penalized(self, assessor):
        knowledge = _make_knowledge(title="")
        report = assessor.assess(knowledge)
        assert report.completeness_score < 15
        assert any("title" in i.lower() for i in report.issues)

    def test_missing_authors_penalized(self, assessor):
        knowledge = _make_knowledge(authors=[])
        report = assessor.assess(knowledge)
        assert report.completeness_score < 15

    def test_missing_year_penalized(self, assessor):
        knowledge = _make_knowledge(year=None)
        report = assessor.assess(knowledge)
        assert report.completeness_score < 15

    def test_missing_keywords_penalized(self, assessor):
        knowledge = _make_knowledge(keywords=[])
        report = assessor.assess(knowledge)
        assert report.completeness_score < 15

    def test_all_fields_present_full_score(self, assessor):
        knowledge = _make_knowledge()
        report = assessor.assess(knowledge)
        assert report.completeness_score == 15


class TestRelevanceScoring:
    """Test relevance score dimension."""

    def test_zero_relevance(self, assessor):
        knowledge = _make_knowledge(relevance_score=0.0)
        report = assessor.assess(knowledge)
        assert report.relevance_score == 0

    def test_high_relevance(self, assessor):
        knowledge = _make_knowledge(relevance_score=0.9)
        report = assessor.assess(knowledge)
        assert report.relevance_score == 9


class TestNeedsReviewFlag:
    """Test auto-flagging for human review."""

    def test_low_quality_flagged(self, assessor):
        """Completely empty extraction should be flagged."""
        knowledge = ExtractedKnowledge(
            title="",
            abstract_zh="",
            key_findings=[],
            methodology="",
            relevance_score=0.0,
        )
        report = assessor.assess(knowledge)
        assert report.needs_review is True
        assert report.score < LOW_QUALITY_THRESHOLD

    def test_high_quality_not_flagged(self, assessor):
        knowledge = _make_knowledge()
        report = assessor.assess(knowledge, source_citations=["1", "2", "3"])
        assert report.needs_review is False


class TestReportSerialization:
    """Test QualityReport serialization."""

    def test_to_dict(self, assessor):
        knowledge = _make_knowledge()
        report = assessor.assess(knowledge)
        d = report.to_dict()
        assert "score" in d
        assert "issues" in d
        assert "needs_review" in d
        assert isinstance(d["issues"], list)


