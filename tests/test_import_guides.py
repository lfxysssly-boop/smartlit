"""Tests for T2.2: Literature software full coverage (9+ guides)."""
from __future__ import annotations

import pytest

from smartlit.import_hub import IMPORT_GUIDES, ImportHub


EXPECTED_SOFTWARE = [
    "zotero", "mendeley", "endnote", "noteexpress",
    "xiaolvjing", "doc2x", "citavi", "paperpile", "readcube",
]


class TestGuideCoverage:
    """Test that IMPORT_GUIDES covers all 9+ expected software."""

    def test_at_least_9_guides(self):
        assert len(IMPORT_GUIDES) >= 9

    def test_all_expected_software_present(self):
        for name in EXPECTED_SOFTWARE:
            assert name in IMPORT_GUIDES, f"Missing guide for {name}"

    def test_each_guide_has_required_fields(self):
        for name, guide in IMPORT_GUIDES.items():
            assert "name" in guide, f"{name} missing 'name'"
            assert "steps" in guide, f"{name} missing 'steps'"
            assert "note" in guide, f"{name} missing 'note'"
            assert len(guide["steps"]) > 20, f"{name} steps too short"

    @pytest.mark.parametrize("software", EXPECTED_SOFTWARE)
    def test_show_guide_returns_content(self, software):
        result = ImportHub.show_guide(software)
        assert len(result) > 50
        assert IMPORT_GUIDES[software]["name"] in result

    def test_list_guides_returns_all(self):
        guides = ImportHub.list_guides()
        for name in EXPECTED_SOFTWARE:
            assert name in guides

    def test_wanfang_weipu_still_present(self):
        """Original wanfang/weipu guides should still be present."""
        assert "wanfang" in IMPORT_GUIDES
        assert "weipu" in IMPORT_GUIDES