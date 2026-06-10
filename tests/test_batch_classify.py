"""Tests for Phase 3 T3.2: Batch AI classification with fuzzy matching."""
import pytest
from pathlib import Path

from smartlit.classifier import ClassificationResult, DocumentClassifier
from smartlit.config import ClassifierConfig
from smartlit.models import LiteratureRecord


class TestFuzzyMatch:
    def test_identical_strings(self):
        assert DocumentClassifier._fuzzy_match("hello world", "hello world") == 1.0

    def test_no_overlap(self):
        assert DocumentClassifier._fuzzy_match("hello", "world") == 0.0

    def test_partial_overlap(self):
        score = DocumentClassifier._fuzzy_match("machine learning algorithms", "machine learning methods")
        assert 0.3 < score < 0.8

    def test_empty_strings(self):
        assert DocumentClassifier._fuzzy_match("", "hello") == 0.0
        assert DocumentClassifier._fuzzy_match("hello", "") == 0.0
        assert DocumentClassifier._fuzzy_match("", "") == 0.0

    def test_case_insensitive(self):
        assert DocumentClassifier._fuzzy_match("Hello World", "hello world") == 1.0


class TestFuzzyClassify:
    def test_fuzzy_classify_match(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        existing = [
            LiteratureRecord(
                file_id="e1", original_path=Path("a.pdf"), file_hash="h1",
                title="Introduction to Machine Learning", category="science",
                research_tags=["ML", "AI"],
            ),
        ]
        result = dc.fuzzy_classify("Introduction to Machine Learning Algorithms", existing, similarity_threshold=0.3)
        assert result is not None
        assert result.category == "science"
        assert result.method == "fuzzy"

    def test_fuzzy_classify_no_match(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        existing = [
            LiteratureRecord(
                file_id="e2", original_path=Path("b.pdf"), file_hash="h2",
                title="Quantum Physics", category="science",
            ),
        ]
        result = dc.fuzzy_classify("Economics of Trade", existing, similarity_threshold=0.5)
        assert result is None

    def test_fuzzy_classify_empty_existing(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        result = dc.fuzzy_classify("Some Title", [], similarity_threshold=0.3)
        assert result is None


class TestBatchClassifyEnhanced:
    def test_batch_classify_mixed(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        records = [
            LiteratureRecord(
                file_id="b1", original_path=Path("a.pdf"), file_hash="hb1",
                category="science", classification_confidence=0.9,
            ),
            LiteratureRecord(
                file_id="b2", original_path=Path("b.pdf"), file_hash="hb2",
                title="Legal Studies in Constitutional Law",
            ),
        ]
        results = dc.batch_classify(records)
        assert len(results) == 2
        assert results[0].method == "skipped"
        assert results[1].category != ""

    def test_batch_classify_progress_callback_called(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        records = [
            LiteratureRecord(file_id=f"bp{i}", original_path=Path(f"p{i}.pdf"), file_hash=f"hp{i}")
            for i in range(5)
        ]
        calls = []
        dc.batch_classify(records, progress_callback=lambda c, t: calls.append(c))
        assert len(calls) == 5
        assert calls == [1, 2, 3, 4, 5]

    def test_batch_classify_empty_list(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        results = dc.batch_classify([])
        assert results == []
