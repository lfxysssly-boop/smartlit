"""Tests for the MarkdownConverter module."""
import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from smartlit.markdown_converter import MarkdownConverter, ConversionResult


# -- Construction ---------------------------------------------------------

class TestConstruction:
    def test_default_backend(self):
        mc = MarkdownConverter()
        assert mc.backend == "cloud_agent"

    def test_all_backends_accepted(self):
        for b in ("cloud_agent", "cloud_v4", "local_cli", "local_python", "markitdown"):
            mc = MarkdownConverter(backend=b)
            assert mc.backend == b

    def test_unknown_backend_returns_none(self, tmp_path):
        mc = MarkdownConverter(backend="nonexistent")
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF")
        # convert() catches exceptions and returns None
        result = mc.convert(dummy)
        assert result is None

    def test_output_dir_created(self, tmp_path):
        out = tmp_path / "new_dir"
        mc = MarkdownConverter(output_dir=out)
        assert out.exists()


# -- convert() basics ----------------------------------------------------

class TestConvertBasics:
    def test_missing_file_returns_none(self, tmp_path):
        mc = MarkdownConverter()
        result = mc.convert(tmp_path / "nonexistent.pdf")
        assert result is None

    def test_convert_returns_conversion_result(self, tmp_path):
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter(backend="markitdown")
        with patch.object(mc, "_convert_markitdown", return_value=ConversionResult(markdown="# Test")):
            result = mc.convert(dummy)
        assert isinstance(result, ConversionResult)
        assert result.markdown == "# Test"
        assert result.output_path is not None

    def test_convert_saves_markdown(self, tmp_path):
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter(backend="markitdown", output_dir=tmp_path / "out")
        with patch.object(mc, "_convert_markitdown", return_value=ConversionResult(markdown="# Hello")):
            result = mc.convert(dummy)
        assert (tmp_path / "out" / "test.md").exists()
        assert (tmp_path / "out" / "test.md").read_text(encoding="utf-8") == "# Hello"


# -- cloud_agent backend -------------------------------------------------

class TestCloudAgent:
    def test_cloud_agent_calls_api(self, tmp_path):
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter(backend="cloud_agent")

        mock_resp_step1 = MagicMock()
        mock_resp_step1.json.return_value = {"code": 0, "data": {"task_id": "abc", "file_url": "https://upload.test"}}

        mock_put = MagicMock()
        mock_put.status_code = 200

        mock_poll_resp = MagicMock()
        mock_poll_resp.json.return_value = {"data": {"state": "done", "markdown_url": "https://md.test"}}

        mock_md_resp = MagicMock()
        mock_md_resp.text = "# Parsed Content"

        with patch("requests.post", return_value=mock_resp_step1), \
             patch("requests.put", return_value=mock_put), \
             patch("requests.get", side_effect=[mock_poll_resp, mock_md_resp]):
            result = mc.convert(dummy)

        assert result is not None
        assert result.markdown == "# Parsed Content"
        assert result.metadata["backend"] == "cloud_agent"

    def test_cloud_agent_error_handling(self, tmp_path):
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter(backend="cloud_agent")

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"code": -1, "msg": "rate limited"}

        with patch("requests.post", return_value=mock_resp):
            result = mc.convert(dummy)
        assert result is None


# -- cloud_v4 backend ----------------------------------------------------

class TestCloudV4:
    def test_cloud_v4_requires_token(self, tmp_path):
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter(backend="cloud_v4", api_token="")
        result = mc.convert(dummy)
        assert result is None

    def test_cloud_v4_submits_task(self, tmp_path):
        """Test cloud_v4 delegates to _upload_for_url and _poll_v4."""
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter(backend="cloud_v4", api_token="test-token")
        mc.api_base_url = "https://api.test"

        mock_result = ConversionResult(
            markdown="# V4 Content", metadata={"backend": "cloud_v4", "task_id": "t1"}
        )
        # Patch at instance level + mock requests.post for the v4 submit call
        mock_requests = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": {"task_id": "v4task1"}}
        mock_requests.post.return_value = mock_resp
        mock_requests.put.return_value = MagicMock(status_code=200)
        mock_requests.get.return_value = MagicMock(
            json=MagicMock(return_value={"code": 0, "data": {"file_url": "https://u.test"}})
        )

        mc._upload_for_url = MagicMock(return_value="https://file.test")
        mc._poll_v4 = MagicMock(return_value=mock_result)

        with patch.dict(sys.modules, {"requests": mock_requests}):
            result = mc._convert_cloud_v4(dummy)

        assert result is not None
        assert result.markdown == "# V4 Content"
        mc._upload_for_url.assert_called_once_with(dummy)


# -- local_cli backend ---------------------------------------------------

class TestLocalCLI:
    def test_local_cli_success(self, tmp_path):
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        out = tmp_path / "out"
        mc = MarkdownConverter(backend="local_cli", output_dir=out, local_cli_path="magic-pdf")

        task_dir = out / "test"
        task_dir.mkdir(parents=True, exist_ok=True)
        (task_dir / "test.md").write_text("# CLI Output", encoding="utf-8")

        mock_result = MagicMock()
        mock_result.returncode = 0

        with patch("subprocess.run", return_value=mock_result):
            result = mc.convert(dummy)

        assert result is not None
        assert result.markdown == "# CLI Output"
        assert result.metadata["backend"] == "local_cli"

    def test_local_cli_failure(self, tmp_path):
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter(backend="local_cli")

        mock_result = MagicMock()
        mock_result.returncode = 1
        mock_result.stderr = "command not found"

        with patch("subprocess.run", return_value=mock_result):
            result = mc.convert(dummy)
        assert result is None


# -- markitdown backend --------------------------------------------------

class TestMarkitdown:
    def test_markitdown_success(self, tmp_path):
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter(backend="markitdown")

        mock_result = MagicMock()
        mock_result.text_content = "# MarkItDown Output"

        mock_markitdown = MagicMock()
        mock_markitdown.MarkItDown.return_value.convert.return_value = mock_result

        with patch.dict(sys.modules, {"markitdown": mock_markitdown}):
            result = mc.convert(dummy)

        assert result is not None
        assert result.markdown == "# MarkItDown Output"
        assert result.metadata["backend"] == "markitdown"

    def test_markitdown_not_installed(self, tmp_path):
        dummy = tmp_path / "test.pdf"
        dummy.write_bytes(b"%PDF-1.4")
        mc = MarkdownConverter(backend="markitdown")

        with patch.dict(sys.modules, {"markitdown": None}):
            result = mc.convert(dummy)
        assert result is None


# -- available_backends --------------------------------------------------

class TestAvailableBackends:
    def test_returns_list(self):
        result = MarkdownConverter.available_backends()
        assert isinstance(result, list)
        assert "cloud_agent" in result
        assert "cloud_v4" in result


# -- ConversionResult dataclass ------------------------------------------

class TestConversionResult:
    def test_defaults(self):
        r = ConversionResult(markdown="test")
        assert r.markdown == "test"
        assert r.metadata == {}
        assert r.images == []
        assert r.tables == []
        assert r.output_path is None

    def test_with_data(self):
        r = ConversionResult(
            markdown="# Title",
            metadata={"backend": "test"},
            images=[{"name": "fig1.png"}],
            tables=[{"type": "table"}],
        )
        assert len(r.images) == 1
        assert len(r.tables) == 1
