"""Tests for the format converter module."""

from pathlib import Path
from unittest.mock import patch, MagicMock, call

import pytest

from smartlit.config import ConverterConfig


@pytest.fixture
def converter_config(tmp_path):
    """Create a ConverterConfig with temp output directory."""
    return ConverterConfig(
        enabled=True,
        libreoffice_path=None,
        output_dir=str(tmp_path / "converted"),
        fallback_to_stub=True,
    )


@pytest.fixture
def converter_config_no_stub(tmp_path):
    """Create a ConverterConfig with stub fallback disabled."""
    return ConverterConfig(
        enabled=True,
        output_dir=str(tmp_path / "converted"),
        fallback_to_stub=False,
    )


@pytest.fixture
def converter(tmp_path):
    """Create a FormatConverter with temp output directory."""
    from smartlit.format_converter import FormatConverter

    config = ConverterConfig(output_dir=str(tmp_path / "converted"))
    return FormatConverter(config=config)


# ── can_convert ──────────────────────────────────────────────────────


class TestCanConvert:
    """Test can_convert for each format."""

    def test_can_convert_docx(self, converter):
        assert converter.can_convert(".docx") is True

    def test_can_convert_caj(self, converter):
        assert converter.can_convert(".caj") is True

    def test_can_convert_nh(self, converter):
        assert converter.can_convert(".nh") is True

    def test_can_convert_kdh(self, converter):
        assert converter.can_convert(".kdh") is True

    def test_can_convert_case_insensitive(self, converter):
        assert converter.can_convert(".DOCX") is True
        assert converter.can_convert(".Caj") is True

    def test_can_convert_pdf_returns_false(self, converter):
        assert converter.can_convert(".pdf") is False

    def test_can_convert_unknown_returns_false(self, converter):
        assert converter.can_convert(".xyz") is False


# ── Unsupported / missing file ───────────────────────────────────────


class TestUnsupportedInput:
    """Test behaviour with unsupported formats and missing files."""

    def test_unsupported_format_returns_none(self, converter, tmp_path):
        """Unsupported format returns None without attempting any tier."""
        pdf_path = tmp_path / "file.xyz"
        pdf_path.write_bytes(b"dummy")

        result = converter.convert(pdf_path)
        assert result is None

    def test_missing_file_returns_none(self, converter, tmp_path):
        """Non-existent file returns None."""
        result = converter.convert(tmp_path / "nope.docx")
        assert result is None

    def test_disabled_converter_returns_none(self, tmp_path):
        """Converter disabled via config returns None."""
        from smartlit.format_converter import FormatConverter

        config = ConverterConfig(
            enabled=False, output_dir=str(tmp_path / "converted")
        )
        fc = FormatConverter(config=config)

        docx = tmp_path / "test.docx"
        docx.write_bytes(b"dummy")

        result = fc.convert(docx)
        assert result is None


# ── Tier 1 – DOCX native conversion ─────────────────────────────────


class TestTier1DocxNative:
    """Test DOCX conversion via python-docx + reportlab."""

    @patch("smartlit.format_converter.HAS_REPORTLAB", True)
    @patch("smartlit.format_converter.HAS_PYTHON_DOCX", True)
    @patch("smartlit.format_converter.rl_canvas")
    @patch("smartlit.format_converter.DocxDocument")
    def test_docx_native_success(
        self, mock_docx, mock_canvas_cls, converter, tmp_path
    ):
        """Tier 1 DOCX conversion succeeds when libraries are available."""
        # Mock python-docx document
        para1 = MagicMock()
        para1.text = "Hello World"
        para2 = MagicMock()
        para2.text = "Second paragraph"
        mock_doc = MagicMock()
        mock_doc.paragraphs = [para1, para2]
        mock_docx.return_value = mock_doc

        # Mock reportlab canvas
        mock_canvas = MagicMock()
        mock_canvas_cls.Canvas.return_value = mock_canvas

        docx_path = tmp_path / "paper.docx"
        docx_path.write_bytes(b"PK dummy docx")

        result = converter.convert(docx_path)

        assert result is not None
        assert result.suffix == ".pdf"
        mock_docx.assert_called_once()
        mock_canvas.save.assert_called_once()

    @patch("smartlit.format_converter.HAS_REPORTLAB", False)
    @patch("smartlit.format_converter.HAS_PYTHON_DOCX", True)
    def test_docx_native_no_reportlab(self, converter, tmp_path):
        """DOCX native fails when reportlab is missing."""
        docx_path = tmp_path / "test.docx"
        docx_path.write_bytes(b"PK dummy")

        # Tier 1 fails, Tier 2 (libreoffice) will also fail, Tier 3 stub fails (no reportlab)
        with patch.object(converter, "_tier2_libreoffice", return_value=None):
            result = converter.convert(docx_path)
        assert result is None

    @patch("smartlit.format_converter.HAS_REPORTLAB", True)
    @patch("smartlit.format_converter.HAS_PYTHON_DOCX", True)
    @patch("smartlit.format_converter.DocxDocument")
    def test_docx_native_exception_falls_through(
        self, mock_docx, converter, tmp_path
    ):
        """Exception in Tier 1 DOCX falls through to next tier."""
        mock_docx.side_effect = Exception("corrupt docx")

        docx_path = tmp_path / "bad.docx"
        docx_path.write_bytes(b"PK bad")

        with patch.object(converter, "_tier2_libreoffice", return_value=Path("/fake.pdf")) as mock_t2:
            result = converter.convert(docx_path)
            mock_t2.assert_called_once()


# ── Tier 1 – CAJ / NH / KDH ─────────────────────────────────────────


class TestTier1RareFormats:
    """Test that CAJ/NH/KDH always fail at Tier 1 (no native parsers)."""

    def test_caj_tier1_returns_none(self, converter, tmp_path):
        caj_path = tmp_path / "paper.caj"
        caj_path.write_bytes(b"CAJ dummy")
        result = converter._tier1_native(caj_path, tmp_path / "out.pdf", ".caj")
        assert result is None

    def test_nh_tier1_returns_none(self, converter, tmp_path):
        nh_path = tmp_path / "paper.nh"
        nh_path.write_bytes(b"NH dummy")
        result = converter._tier1_native(nh_path, tmp_path / "out.pdf", ".nh")
        assert result is None

    def test_kdh_tier1_returns_none(self, converter, tmp_path):
        kdh_path = tmp_path / "paper.kdh"
        kdh_path.write_bytes(b"KDH dummy")
        result = converter._tier1_native(kdh_path, tmp_path / "out.pdf", ".kdh")
        assert result is None


# ── Tier 2 – LibreOffice ─────────────────────────────────────────────


class TestTier2LibreOffice:
    """Test Tier 2 virtual-print conversion."""

    @patch("smartlit.format_converter.subprocess.run")
    @patch("smartlit.format_converter.shutil.which")
    def test_libreoffice_success(
        self, mock_which, mock_run, converter, tmp_path
    ):
        """LibreOffice conversion succeeds when binary is found."""
        mock_which.return_value = "/usr/bin/libreoffice"

        # Simulate LibreOffice creating the output file
        def fake_run(cmd, **kwargs):
            output_dir = Path(cmd[cmd.index("--outdir") + 1])
            input_file = Path(cmd[-1])
            (output_dir / f"{input_file.stem}.pdf").write_bytes(b"%PDF-1.4 fake")
            return MagicMock(returncode=0)

        mock_run.side_effect = fake_run

        docx_path = tmp_path / "test.docx"
        docx_path.write_bytes(b"PK dummy")

        # Bypass Tier 1
        with patch.object(converter, "_tier1_native", return_value=None):
            result = converter.convert(docx_path)

        assert result is not None
        assert result.name == "test.pdf"
        mock_which.assert_called()

    @patch("smartlit.format_converter.shutil.which", return_value=None)
    def test_libreoffice_not_found(self, mock_which, converter, tmp_path):
        """Tier 2 returns None when LibreOffice is not installed."""
        docx_path = tmp_path / "test.docx"
        docx_path.write_bytes(b"PK dummy")

        result = converter._tier2_libreoffice(docx_path, tmp_path / "out.pdf")
        assert result is None

    @patch("smartlit.format_converter.subprocess.run")
    @patch("smartlit.format_converter.shutil.which")
    def test_libreoffice_nonzero_exit(
        self, mock_which, mock_run, converter, tmp_path
    ):
        """Tier 2 returns None when LibreOffice exits with error."""
        mock_which.return_value = "/usr/bin/libreoffice"
        mock_run.return_value = MagicMock(returncode=1, stderr=b"Error")

        docx_path = tmp_path / "test.docx"
        docx_path.write_bytes(b"PK dummy")

        result = converter._tier2_libreoffice(docx_path, tmp_path / "out.pdf")
        assert result is None

    @patch("smartlit.format_converter.subprocess.run")
    @patch("smartlit.format_converter.shutil.which")
    def test_libreoffice_timeout(
        self, mock_which, mock_run, converter, tmp_path
    ):
        """Tier 2 returns None on timeout."""
        import subprocess

        mock_which.return_value = "/usr/bin/libreoffice"
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="lo", timeout=120)

        docx_path = tmp_path / "test.docx"
        docx_path.write_bytes(b"PK dummy")

        result = converter._tier2_libreoffice(docx_path, tmp_path / "out.pdf")
        assert result is None

    def test_configured_libreoffice_path(self, tmp_path):
        """Uses configured libreoffice_path when set."""
        from smartlit.format_converter import FormatConverter

        fake_lo = tmp_path / "libreoffice.exe"
        fake_lo.write_bytes(b"fake")

        config = ConverterConfig(
            libreoffice_path=str(fake_lo),
            output_dir=str(tmp_path / "converted"),
        )
        fc = FormatConverter(config=config)

        result = fc._find_libreoffice()
        assert result == fake_lo

    def test_configured_libreoffice_path_missing(self, tmp_path):
        """Returns None when configured path does not exist."""
        from smartlit.format_converter import FormatConverter

        config = ConverterConfig(
            libreoffice_path=str(tmp_path / "nonexistent.exe"),
            output_dir=str(tmp_path / "converted"),
        )
        fc = FormatConverter(config=config)

        result = fc._find_libreoffice()
        assert result is None


# ── Tier 3 – Stub PDF ────────────────────────────────────────────────


class TestTier3Stub:
    """Test Tier 3 stub PDF creation."""

    @patch("smartlit.format_converter.HAS_REPORTLAB", True)
    @patch("smartlit.format_converter.rl_canvas")
    def test_stub_pdf_created(self, mock_canvas_cls, converter, tmp_path):
        """Tier 3 creates a stub PDF when fallback_to_stub is True."""
        mock_canvas = MagicMock()
        mock_canvas_cls.Canvas.return_value = mock_canvas
        mock_canvas_cls.A4 = (595.27, 841.89)

        output_path = tmp_path / "stub.pdf"
        result = converter._tier3_stub(
            tmp_path / "paper.caj", output_path, ".caj"
        )

        assert result is not None
        assert result == output_path
        mock_canvas.save.assert_called_once()

    @patch("smartlit.format_converter.HAS_REPORTLAB", False)
    def test_stub_no_reportlab(self, converter, tmp_path):
        """Tier 3 returns None when reportlab is not available."""
        output_path = tmp_path / "stub.pdf"
        result = converter._tier3_stub(
            tmp_path / "paper.caj", output_path, ".caj"
        )
        assert result is None

    @patch("smartlit.format_converter.HAS_REPORTLAB", True)
    @patch("smartlit.format_converter.rl_canvas")
    def test_stub_exception_returns_none(self, mock_canvas_cls, converter, tmp_path):
        """Tier 3 returns None when canvas creation fails."""
        mock_canvas_cls.Canvas.side_effect = IOError("disk full")

        output_path = tmp_path / "stub.pdf"
        result = converter._tier3_stub(
            tmp_path / "paper.caj", output_path, ".caj"
        )
        assert result is None

    def test_stub_disabled_by_config(self, converter_config_no_stub, tmp_path):
        """Tier 3 is skipped when fallback_to_stub is False."""
        from smartlit.format_converter import FormatConverter

        fc = FormatConverter(config=converter_config_no_stub)

        caj_path = tmp_path / "test.caj"
        caj_path.write_bytes(b"CAJ dummy")

        with patch.object(fc, "_tier1_native", return_value=None), \
             patch.object(fc, "_tier2_libreoffice", return_value=None):
            result = fc.convert(caj_path)

        assert result is None


# ── Full tier degradation chain ──────────────────────────────────────


class TestTierDegradation:
    """Test that the converter tries tiers in order: 1 → 2 → 3."""

    @patch("smartlit.format_converter.HAS_REPORTLAB", True)
    @patch("smartlit.format_converter.rl_canvas")
    def test_tier1_fails_tier2_fails_tier3_succeeds(
        self, mock_canvas_cls, converter, tmp_path
    ):
        """When Tier 1 and 2 fail, Tier 3 stub is created."""
        mock_canvas = MagicMock()
        mock_canvas_cls.Canvas.return_value = mock_canvas

        docx_path = tmp_path / "test.docx"
        docx_path.write_bytes(b"PK dummy")

        with patch.object(converter, "_tier1_native", return_value=None), \
             patch.object(converter, "_tier2_libreoffice", return_value=None):
            result = converter.convert(docx_path)

        assert result is not None
        assert result.suffix == ".pdf"
        mock_canvas.save.assert_called_once()

    @patch("smartlit.format_converter.HAS_REPORTLAB", False)
    def test_all_tiers_fail_returns_none(self, converter, tmp_path):
        """When all tiers fail (and no reportlab for stub), returns None."""
        docx_path = tmp_path / "test.docx"
        docx_path.write_bytes(b"PK dummy")

        with patch.object(converter, "_tier1_native", return_value=None), \
             patch.object(converter, "_tier2_libreoffice", return_value=None):
            result = converter.convert(docx_path)

        assert result is None

    def test_tier1_succeeds_skips_tier2_and_3(self, converter, tmp_path):
        """When Tier 1 succeeds, Tier 2 and 3 are not called."""
        docx_path = tmp_path / "test.docx"
        docx_path.write_bytes(b"PK dummy")

        fake_output = converter.output_dir / "test.pdf"

        with patch.object(converter, "_tier1_native", return_value=fake_output) as mock_t1, \
             patch.object(converter, "_tier2_libreoffice") as mock_t2, \
             patch.object(converter, "_tier3_stub") as mock_t3:
            result = converter.convert(docx_path)

        assert result == fake_output
        mock_t1.assert_called_once()
        mock_t2.assert_not_called()
        mock_t3.assert_not_called()


# ── Output directory creation ─────────────────────────────────────────


class TestOutputDirectory:
    """Test that the output directory is created on init."""

    def test_output_dir_created(self, tmp_path):
        """Output directory is created when it does not exist."""
        from smartlit.format_converter import FormatConverter

        out = tmp_path / "new_output" / "converted"
        config = ConverterConfig(output_dir=str(out))

        fc = FormatConverter(config=config)

        assert fc.output_dir.exists()
        assert fc.output_dir == out

    def test_output_dir_already_exists(self, tmp_path):
        """No error when output directory already exists."""
        from smartlit.format_converter import FormatConverter

        out = tmp_path / "existing"
        out.mkdir()
        config = ConverterConfig(output_dir=str(out))

        fc = FormatConverter(config=config)
        assert fc.output_dir.exists()


# ── Config integration ────────────────────────────────────────────────


class TestConfigIntegration:
    """Test ConverterConfig defaults and SmartLitConfig integration."""

    def test_converter_config_defaults(self):
        config = ConverterConfig()
        assert config.enabled is True
        assert config.libreoffice_path is None
        assert config.output_dir == "converted_output"
        assert config.fallback_to_stub is True

    def test_smartlit_config_has_converter(self):
        from smartlit.config import SmartLitConfig

        cfg = SmartLitConfig()
        assert hasattr(cfg, "converter")
        assert isinstance(cfg.converter, ConverterConfig)

    def test_converter_config_from_dict(self):
        from smartlit.config import SmartLitConfig

        data = {
            "converter": {
                "enabled": False,
                "output_dir": "my_output",
                "fallback_to_stub": False,
            }
        }
        cfg = SmartLitConfig.model_validate(data)
        assert cfg.converter.enabled is False
        assert cfg.converter.output_dir == "my_output"
        assert cfg.converter.fallback_to_stub is False


@pytest.mark.parametrize("kind", ["caj", "docx"])
def test_converter_exit_zero_does_not_reuse_a_previous_pdf(converter, tmp_path, monkeypatch, kind):
    """An old artifact does not prove this conversion wrote a new document."""
    source = tmp_path / f"paper.{kind}"
    source.write_bytes(b"fixture")
    output = converter.output_dir / "paper.pdf"
    output.write_bytes(b"previous PDF")
    binary = tmp_path / "converter"
    binary.touch()
    monkeypatch.setattr(converter, "_find_caj2pdf", lambda: binary)
    monkeypatch.setattr(converter, "_find_libreoffice", lambda: binary)
    monkeypatch.setattr("smartlit.format_converter.subprocess.run", lambda *a, **k: MagicMock(returncode=0, stderr=b""))
    runner = converter._convert_caj_native if kind == "caj" else converter._tier2_libreoffice
    assert runner(source, output) is None
    assert output.read_bytes() == b"previous PDF"
