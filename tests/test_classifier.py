"""Tests for smartlit.classifier (Phase 4 T4.2)."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from smartlit.classifier import DocumentClassifier, ClassificationResult
from smartlit.config import ClassifierConfig


class TestClassifierConfig:
    """Test ClassifierConfig defaults."""

    def test_default_categories(self):
        cfg = ClassifierConfig()
        assert "medical" in cfg.categories
        assert "other" in cfg.categories
        assert len(cfg.categories) >= 14

    def test_default_threshold(self):
        cfg = ClassifierConfig()
        assert cfg.confidence_threshold == 0.7

    def test_llm_enabled_by_default(self):
        cfg = ClassifierConfig()
        assert cfg.use_llm is True
        assert cfg.fallback_to_rules is True


class TestClassificationResult:
    """Test ClassificationResult dataclass."""

    def test_to_dict(self):
        r = ClassificationResult(category="medicine", confidence=0.9, method="llm", details="test")
        d = r.to_dict()
        assert d["category"] == "medicine"
        assert d["confidence"] == 0.9
        assert d["method"] == "llm"


class TestDocumentClassifier:
    """Test DocumentClassifier classification logic."""

    def test_rule_based_medical(self):
        cfg = ClassifierConfig(use_llm=False)
        classifier = DocumentClassifier(config=cfg)
        result = classifier.classify(title="Clinical Trial of New Drug")
        assert result.category == "medical"
        assert result.method == "rule"
        assert result.confidence > 0

    def test_rule_based_economics(self):
        cfg = ClassifierConfig(use_llm=False)
        classifier = DocumentClassifier(config=cfg)
        result = classifier.classify(title="Financial Market Analysis")
        assert result.category == "economics"
        assert result.method == "rule"

    def test_rule_based_engineering(self):
        cfg = ClassifierConfig(use_llm=False)
        classifier = DocumentClassifier(config=cfg)
        result = classifier.classify(title="Software Engineering Best Practices")
        assert result.category == "engineering"
        assert result.method == "rule"

    def test_rule_no_match_returns_other(self):
        cfg = ClassifierConfig(use_llm=False)
        classifier = DocumentClassifier(config=cfg)
        result = classifier.classify(title="Random Paper Title XYZ")
        assert result.category == "other"
        assert result.confidence == 0.0

    def test_disabled_classifier(self):
        cfg = ClassifierConfig(enabled=False)
        classifier = DocumentClassifier(config=cfg)
        result = classifier.classify(title="Medical Research")
        assert result.category == "other"
        assert result.method == "disabled"

    def test_chinese_keywords(self):
        cfg = ClassifierConfig(use_llm=False)
        classifier = DocumentClassifier(config=cfg)
        result = classifier.classify(title="医学影像诊断研究")
        assert result.category == "medical"

    def test_confidence_in_range(self):
        cfg = ClassifierConfig(use_llm=False)
        classifier = DocumentClassifier(config=cfg)
        result = classifier.classify(title="Some Title", file_path="/path/to/paper.pdf")
        assert 0.0 <= result.confidence <= 1.0

    def test_category_mapped_to_other_if_not_allowed(self):
        cfg = ClassifierConfig(use_llm=False, categories=["science", "other"])
        classifier = DocumentClassifier(config=cfg)
        result = classifier.classify(title="Medical Research Paper")
        assert result.category == "other"  # medicine not in allowed list

    def test_ensemble_uses_rules_when_no_llm(self):
        cfg = ClassifierConfig(use_llm=True, fallback_to_rules=True)
        classifier = DocumentClassifier(config=cfg)
        # LLM will fail since no API key, should fallback to rules
        result = classifier.classify(title="Clinical Drug Trial")
        assert result.category in ("medical", "other")
        assert result.method in ("rule", "ensemble")

    def test_ensemble_llm_failure_fallback(self):
        cfg = ClassifierConfig(use_llm=True, fallback_to_rules=True)
        classifier = DocumentClassifier(config=cfg)
        with patch.object(classifier, '_classify_llm', return_value=ClassificationResult(
            category="other", confidence=0.0, method="rule", details="fallback"
        )):
            result = classifier.classify(title="Clinical Drug Trial")
            assert result.method == "rule"

    def test_ensemble_agreement_boosts_confidence(self):
        cfg = ClassifierConfig(use_llm=True, fallback_to_rules=True)
        classifier = DocumentClassifier(config=cfg)
        rule_result = ClassificationResult(category="medicine", confidence=0.6, method="rule")
        llm_result = ClassificationResult(category="medicine", confidence=0.8, method="llm")
        with patch.object(classifier, '_classify_rules', return_value=rule_result):
            with patch.object(classifier, '_classify_llm', return_value=llm_result):
                result = classifier.classify(title="Medical Research")
                assert result.method == "ensemble"
                assert result.confidence > 0.6

    def test_metadata_included_in_detection(self):
        cfg = ClassifierConfig(use_llm=False)
        classifier = DocumentClassifier(config=cfg)
        result = classifier.classify(
            title="Some Paper",
            keywords=["clinical", "trial", "patient"],
        )
        assert result.category == "medical"
