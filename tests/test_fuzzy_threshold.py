"""Tests for P1.4: Fuzzy match threshold configurable."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smartlit.classifier import ClassificationResult, DocumentClassifier
from smartlit.config import ClassifierConfig


class TestFuzzyThresholdConfig:
    """Verify fuzzy_similarity_threshold is configurable."""

    def test_default_value(self) -> None:
        """Default threshold should be 0.3."""
        config = ClassifierConfig()
        assert config.fuzzy_similarity_threshold == 0.3

    def test_custom_value(self) -> None:
        """Threshold should be settable."""
        config = ClassifierConfig(fuzzy_similarity_threshold=0.5)
        assert config.fuzzy_similarity_threshold == 0.5

    def test_boundary_zero(self) -> None:
        """Threshold 0.0 should be valid."""
        config = ClassifierConfig(fuzzy_similarity_threshold=0.0)
        assert config.fuzzy_similarity_threshold == 0.0

    def test_boundary_one(self) -> None:
        """Threshold 1.0 should be valid."""
        config = ClassifierConfig(fuzzy_similarity_threshold=1.0)
        assert config.fuzzy_similarity_threshold == 1.0

    def test_below_zero_rejected(self) -> None:
        """Threshold below 0.0 should be rejected."""
        with pytest.raises(ValidationError):
            ClassifierConfig(fuzzy_similarity_threshold=-0.1)

    def test_above_one_rejected(self) -> None:
        """Threshold above 1.0 should be rejected."""
        with pytest.raises(ValidationError):
            ClassifierConfig(fuzzy_similarity_threshold=1.1)

    def test_fuzzy_classify_uses_threshold(self) -> None:
        """fuzzy_classify should respect the threshold parameter."""
        config = ClassifierConfig(fuzzy_similarity_threshold=0.9)
        classifier = DocumentClassifier(config=config)

        class MockRecord:
            title = "Test Paper Title"
            category = "science"
            research_tags = []

        # With high threshold, a different title should not match
        result = classifier.fuzzy_classify(
            "Completely Different Title About Art",
            [MockRecord()],
            similarity_threshold=config.fuzzy_similarity_threshold,
        )
        assert result is None

    def test_fuzzy_classify_partial_match_low_threshold(self) -> None:
        """With low threshold, partial word overlap should match."""
        config = ClassifierConfig(fuzzy_similarity_threshold=0.1)
        classifier = DocumentClassifier(config=config)

        class MockRecord:
            title = "Test Paper Title"
            category = "science"
            research_tags = []

        # "Test" is shared between both titles -> Jaccard > 0
        result = classifier.fuzzy_classify(
            "Test Something Else",
            [MockRecord()],
            similarity_threshold=config.fuzzy_similarity_threshold,
        )
        assert result is not None
        assert result.category == "science"

    def test_fuzzy_classify_high_threshold_no_match(self) -> None:
        """With high threshold, low-similarity titles should not match."""
        config = ClassifierConfig(fuzzy_similarity_threshold=0.9)
        classifier = DocumentClassifier(config=config)

        class MockRecord:
            title = "Test Paper Title"
            category = "science"
            research_tags = []

        # Only "Test" shared, Jaccard ~0.2, below 0.9
        result = classifier.fuzzy_classify(
            "Test Something Else Entirely Different",
            [MockRecord()],
            similarity_threshold=config.fuzzy_similarity_threshold,
        )
        assert result is None