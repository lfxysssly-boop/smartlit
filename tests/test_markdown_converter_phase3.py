"""Tests for MarkdownConverter Phase 3 enhancements (T3.1 + T3.2).

Covers: auto-fallback, Office format routing, pre-checks,
MarkItDown table extraction, new constructor params.
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

import pytest

from smartlit.markdown_converter import ConversionResult, MarkdownConverter


# =====================================================================
# Constructor / New params
# =====================================================================

class TestMarkdownConverterPhase3Init:
    def test_default_phase3_params(self):
        mc = MarkdownConverter()
        assert mc.auto_fallback is True
        assert mc.preferred_backend_for_office == "markitdown"
        assert mc.max_pages == 200
        assert mc.max_file_size_mb == 200
        assert mc._office_extensions == {".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".html", ".htm"}

    def test_custom_phase3_params(self):
        mc = MarkdownConverter(
            auto_fallback=False,
            preferred_backend_for_office="local_cli",
            max_pages=50,
            max_file_size_mb=100,
        )
        assert mc.auto_fallback is False
        assert mc.preferred_backend_for_office == "local_cli"
        assert mc.max_pages == 50
        assert mc.max_file_size_mb == 100

    def test_fallback_chain_order(self):
        mc = MarkdownConverter()
        assert mc._fallback_chain == ["local_cli", "markitdown"]


# =====================================================================
# Pre-checks
# =====================================================================

class TestPrechecks:
    def test_precheck_file_size_ok(self, tmp_path):
        f = tmp_path / "small.pdf"
        f.write_bytes(b"x" * 1024)  # 1 KB
        mc = MarkdownConverter(max_file_size_mb=10)
        assert mc._precheck_file_size(f) is True

    def test_precheck_file_size_too_large(self, tmp_path):
        f = tmp_path / "big.pdf"
        f.write_bytes(b"x" * (2 * 1024 * 1024))  # 2 MB
        mc = MarkdownConverter(max_file_size_mb=1)
        assert mc._precheck_file_size(f) is False

    def test_precheck_page_count_non_pdf(self, tmp_path):
        f = tmp_path / "doc.docx"
        f.write_bytes(b"fake")
        mc = MarkdownConverter()
        assert mc._precheck_page_count(f) is True

    @patch("smartlit.markdown_converter.fitz", create=True)
    def test_precheck_page_count_ok(self, mock_fitz, tmp_path):
        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF-1.4")
        mock_doc = MagicMock()
        mock_doc.__len__ = MagicMock(return_value=10)
        mock_fitz.open.return_value = mock_doc

        mc = MarkdownConverter(max_pages=20)
        # Need to import fitz-like object in the module
        with patch.dict("sys.modules", {"fitz": mock_fitz}):
            assert mc._precheck_page_count(f) is True

    def test_precheck_page_count_no_pymupdf(self, tmp_path):
        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter()
        # Without fitz installed, should return True (graceful)
        assert mc._precheck_page_count(f) is True


# =====================================================================
# Office format routing
# =====================================================================

class TestOfficeRouting:
    def test_choose_backend_office_docx(self):
        mc = MarkdownConverter(backend="cloud_agent", preferred_backend_for_office="markitdown")
        assert mc._choose_backend(".docx") == "markitdown"

    def test_choose_backend_office_xlsx(self):
        mc = MarkdownConverter(backend="cloud_agent", preferred_backend_for_office="markitdown")
        assert mc._choose_backend(".xlsx") == "markitdown"

    def test_choose_backend_pdf_uses_default(self):
        mc = MarkdownConverter(backend="cloud_agent", preferred_backend_for_office="markitdown")
        assert mc._choose_backend(".pdf") == "cloud_agent"

    def test_choose_backend_office_empty_preference(self):
        mc = MarkdownConverter(backend="cloud_agent", preferred_backend_for_office="")
        assert mc._choose_backend(".docx") == "cloud_agent"


# =====================================================================
# Fallback
# =====================================================================

class TestAutoFallback:
    def test_try_fallback_skips_failed(self):
        mc = MarkdownConverter()
        mc._dispatch_with_backend = MagicMock(return_value=None)
        result = mc._try_fallback(Path("test.pdf"), "cloud_agent")
        # Failed cloud conversions may only fall back to local parsers.
        assert [entry.args[1] for entry in mc._dispatch_with_backend.call_args_list] == [
            "local_cli", "markitdown"
        ]

    def test_try_fallback_stops_on_success(self):
        mc = MarkdownConverter()
        success_result = ConversionResult(markdown="ok", metadata={})
        call_count = [0]

        def side_effect(path, backend):
            call_count[0] += 1
            if backend == "local_cli":
                return success_result
            return None

        mc._dispatch_with_backend = MagicMock(side_effect=side_effect)
        result = mc._try_fallback(Path("test.pdf"), "cloud_agent")
        assert result is not None
        assert result.metadata["fallback_from"] == "cloud_agent"
        assert result.metadata["fallback_to"] == "local_cli"

    def test_try_fallback_all_fail(self):
        mc = MarkdownConverter()
        mc._dispatch_with_backend = MagicMock(return_value=None)
        result = mc._try_fallback(Path("test.pdf"), "cloud_agent")
        assert result is None

    def test_try_fallback_unknown_backend(self):
        mc = MarkdownConverter()
        mc._dispatch_with_backend = MagicMock(return_value=None)
        result = mc._try_fallback(Path("test.pdf"), "unknown")
        # Should try from index 0 (since unknown is not in chain)
        assert mc._dispatch_with_backend.call_count == 2


# =====================================================================
# Convert with auto-fallback
# =====================================================================

class TestConvertWithFallback:
    def test_convert_fallback_on_none(self, tmp_path):
        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF-1.4 fake")

        mc = MarkdownConverter(backend="cloud_agent", auto_fallback=True, output_dir=tmp_path / "out")
        success = ConversionResult(markdown="fallback result", metadata={})

        with patch.object(mc, "_dispatch_with_backend") as mock_dispatch:
            mock_dispatch.side_effect = [None, success]
            result = mc.convert(f)
            assert result is not None
            assert result.markdown == "fallback result"

    def test_convert_no_fallback_when_disabled(self, tmp_path):
        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF-1.4 fake")

        mc = MarkdownConverter(backend="cloud_agent", auto_fallback=False, output_dir=tmp_path / "out")

        with patch.object(mc, "_dispatch_with_backend", return_value=None):
            result = mc.convert(f)
            assert result is None

    def test_convert_fallback_on_exception(self, tmp_path):
        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF-1.4 fake")

        mc = MarkdownConverter(backend="cloud_agent", auto_fallback=True, output_dir=tmp_path / "out")
        success = ConversionResult(markdown="recovered", metadata={})

        with patch.object(mc, "_dispatch_with_backend") as mock_dispatch:
            mock_dispatch.side_effect = [RuntimeError("API down"), success]
            result = mc.convert(f)
            assert result is not None
            assert result.markdown == "recovered"


# =====================================================================
# MarkItDown table extraction
# =====================================================================

class TestMarkitdownTableExtraction:
    def test_extract_tables_from_markdown(self):
        md = """Some intro text.

| Col A | Col B |
| --- | --- |
| 1 | 2 |
| 3 | 4 |

More text."""
        tables = MarkdownConverter._extract_tables_from_markdown(md)
        assert len(tables) == 1
        assert tables[0]["headers"] == ["Col A", "Col B"]
        assert tables[0]["source"] == "markdown"

    def test_extract_tables_empty(self):
        assert MarkdownConverter._extract_tables_from_markdown("") == []
        assert MarkdownConverter._extract_tables_from_markdown("No tables here") == []


# =====================================================================
# Integration: convert() with office routing
# =====================================================================

class TestConvertOfficeRouting:
    def test_office_file_uses_preferred_backend(self, tmp_path):
        f = tmp_path / "doc.docx"
        f.write_bytes(b"PK fake docx")

        mc = MarkdownConverter(backend="cloud_agent", preferred_backend_for_office="markitdown", output_dir=tmp_path / "out")

        with patch.object(mc, "_dispatch_with_backend") as mock_dispatch:
            mock_dispatch.return_value = ConversionResult(markdown="docx content", metadata={})
            result = mc.convert(f)
            assert result is not None
            # Should have been called with markitdown, not cloud_agent
            mock_dispatch.assert_called_once_with(f, "markitdown")
