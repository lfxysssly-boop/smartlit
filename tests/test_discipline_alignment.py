"""Tests for P1.8: Discipline detection aligned with classifier categories."""
from __future__ import annotations

from smartlit.ai_engine import _DISCIPLINE_PATTERNS, detect_discipline
from smartlit.config import ClassifierConfig


class TestDisciplineAlignment:
    """Verify detect_discipline results are always in ClassifierConfig.categories."""

    def test_all_patterns_in_categories(self) -> None:
        """Every discipline pattern name must be in the allowed categories."""
        config = ClassifierConfig()
        for template_name, _keywords in _DISCIPLINE_PATTERNS:
            assert template_name in config.categories, (
                f"Discipline pattern '{template_name}' not in ClassifierConfig.categories: "
                f"{config.categories}"
            )

    def test_categories_count(self) -> None:
        """ClassifierConfig should have 13 disciplines + 'other' = 14 categories."""
        config = ClassifierConfig()
        assert len(config.categories) == 14, (
            f"Expected 14 categories, got {len(config.categories)}: {config.categories}"
        )
        assert "other" in config.categories

    def test_detect_returns_known_category(self) -> None:
        """detect_discipline with known keywords should return a valid category."""
        config = ClassifierConfig()
        result = detect_discipline(title="Clinical trial of new drug therapy")
        assert result is not None
        assert result in config.categories

    def test_detect_medical(self) -> None:
        """Medical keywords should detect 'medical'."""
        assert detect_discipline(title="临床药物治疗研究") == "medical"

    def test_detect_engineering(self) -> None:
        """Engineering keywords should detect 'engineering'."""
        assert detect_discipline(title="Computer software engineering") == "engineering"

    def test_detect_returns_none_for_unknown(self) -> None:
        """Unknown content should return None."""
        result = detect_discipline(title="xyzzy blorp quux 12345")
        assert result is None

    def test_all_13_disciplines_present(self) -> None:
        """All 13 discipline names from patterns should be in categories."""
        expected = {name for name, _ in _DISCIPLINE_PATTERNS}
        config = ClassifierConfig()
        actual = set(config.categories) - {"other"}
        assert expected == actual, (
            f"Mismatch: patterns={expected}, categories={actual}"
        )