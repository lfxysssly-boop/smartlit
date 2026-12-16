"""Markdown conversion module for SmartLit.

Provides multiple backends for converting documents (PDF, DOCX, etc.) to Markdown:
  - MinerU Cloud Agent API (no token, 10MB/20 pages)
  - MinerU Cloud v4 API (token required, 200MB/200 pages)
  - MinerU Local CLI (subprocess, requires magic-pdf in PATH)
  - MinerU Local Python API (requires magic-pdf package)
  - Microsoft markitdown (requires markitdown package)

Each backend is wrapped with optional-import guards so the module remains
loadable even when only a subset of backends is installed.
"""
from __future__ import annotations

import json
import os
import time
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.markdown_converter")

# Per-backend file size (MB) and page count limits
# (hard_limit, soft_limit) — hard: block, soft: warn
_BACKEND_LIMITS: dict[str, dict[str, tuple[int | None, int | None]]] = {
    "cloud_agent": {"size_mb": (10, 8), "pages": (20, 15)},
    "cloud_v4":    {"size_mb": (200, 150), "pages": (200, 150)},
    "local_cli":   {"size_mb": (None, 500), "pages": (None, 500)},
    "local_python": {"size_mb": (None, 500), "pages": (None, 500)},
    "markitdown":  {"size_mb": (50, 30), "pages": (None, None)},
}


@dataclass
class ConversionResult:
    """Result from a document-to-Markdown conversion."""
    markdown: str
    metadata: dict[str, Any] = field(default_factory=dict)
    images: list[dict[str, Any]] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    output_path: Path | None = None


class MarkdownConverter:
    """Unified Markdown converter with pluggable backends.

    Supported backends (set via *backend* parameter):
      ``cloud_agent``   MinerU Agent API — no token, 10 MB / 20 pages
      ``cloud_v4``      MinerU v4 API — token required, 200 MB / 200 pages
      ``local_cli``     MinerU CLI via subprocess
      ``local_python``  MinerU Python API (``magic_pdf`` package)
      ``markitdown``    Microsoft markitdown library
    """

    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".html", ".htm"}

    def __init__(
        self,
        backend: str = "markitdown",
        output_dir: Path | str = "parsed_output",
        # Cloud settings
        api_token: str | None = None,
        api_token_env: str = "MINERU_API_TOKEN",
        api_base_url: str = "https://mineru.net/api",
        model_version: str = "vlm",
        language: str = "ch",
        poll_timeout: int = 300,
        poll_interval: int = 5,
        enable_ocr: bool = False,
        enable_formula: bool = True,
        # Local settings
        local_cli_path: str = "magic-pdf",
        local_backend: str = "pipeline",
        # General
        memory_limit_mb: int = 2048,
        # Phase 3: Enhanced options
        auto_fallback: bool = True,
        preferred_backend_for_office: str = "markitdown",
        max_pages: int = 200,
        max_file_size_mb: int = 200,
        allow_cloud_upload: bool = False,
    ) -> None:
        self.backend = backend
        self.allow_cloud_upload = allow_cloud_upload
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.api_token = api_token or os.environ.get(api_token_env, "")
        self.api_base_url = api_base_url.rstrip("/")
        self.model_version = model_version
        self.language = language
        self.poll_timeout = poll_timeout
        self.poll_interval = poll_interval
        self.enable_ocr = enable_ocr
        self.enable_formula = enable_formula
        self.local_cli_path = local_cli_path
        self.local_backend = local_backend
        self.memory_limit_mb = memory_limit_mb
        self.auto_fallback = auto_fallback
        self.preferred_backend_for_office = preferred_backend_for_office
        self.max_pages = max_pages
        self.max_file_size_mb = max_file_size_mb
        # Even after opting in, fallback must never select a remote service.
        self._fallback_chain = ["local_cli", "markitdown"]
        self._office_extensions = {".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".html", ".htm"}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def convert(self, file_path: Path, *, output_id: str | None = None) -> ConversionResult | None:
        """Convert a document to Markdown using the configured backend.

        Phase 3 enhancements:
        - Office format auto-routing to preferred backend
        - Pre-checks (file size, page count)
        - Auto-fallback chain on failure

        Returns a ``ConversionResult`` or ``None`` on failure.
        """
        file_path = Path(file_path)
        if output_id is not None and not output_id.isalnum():
            raise ValueError("Markdown output ID must be alphanumeric")
        if not file_path.exists():
            logger.error("File not found: %s", file_path)
            return None

        ext = file_path.suffix.lower()
        if ext not in self.SUPPORTED_EXTENSIONS:
            logger.warning("Unsupported extension %s for %s", ext, file_path.name)

        # Phase 3: Pre-check file size
        if not self._precheck_file_size(file_path):
            return None

        # Phase 3: Choose effective backend
        effective_backend = self._choose_backend(ext)

        try:
            logger.info("Converting %s (backend=%s)", file_path.name, effective_backend)
            try:
                result = self._dispatch_with_backend(file_path, effective_backend)
            except Exception:
                logger.exception("Backend %s failed for %s", effective_backend, file_path.name)
                result = None

            # Persist successful fallbacks just like primary conversions.
            if result is None and self.auto_fallback:
                result = self._try_fallback(file_path, effective_backend)

            if result is not None:
                # Phase 3: Extract tables from Markdown if none found
                if not result.tables and result.markdown:
                    result.tables = self._extract_tables_from_markdown(result.markdown)

                # Persist output
                md_path = self.output_dir / f"{output_id or file_path.stem}.md"
                md_path.write_text(result.markdown, encoding="utf-8")
                result.output_path = md_path
                logger.info("Conversion complete: %s (%d chars)", file_path.name, len(result.markdown))
            return result
        except Exception:
            logger.exception("Conversion failed: %s", file_path)
            return None

    # ------------------------------------------------------------------
    # Dispatcher
    # ------------------------------------------------------------------

    def _dispatch(self, file_path: Path) -> ConversionResult | None:
        """Route to the active backend."""
        return self._dispatch_with_backend(file_path, self.backend)

    def _require_cloud_upload(self) -> None:
        if self.allow_cloud_upload is not True:
            raise PermissionError("MinerU uploads require mineru.allow_cloud_upload: true")

    def _dispatch_with_backend(self, file_path: Path, backend: str) -> ConversionResult | None:
        """Route to a specific backend (including Office overrides)."""
        if backend in ("cloud_agent", "cloud_v4") and self.allow_cloud_upload is not True:
            logger.warning("Skipping %s: mineru.allow_cloud_upload is not enabled", backend)
            return None
        dispatch = {
            "cloud_agent": self._convert_cloud_agent,
            "cloud_v4": self._convert_cloud_v4,
            "local_cli": self._convert_local_cli,
            "local_python": self._convert_local_python,
            "markitdown": self._convert_markitdown,
        }
        handler = dispatch.get(backend)
        if handler is None:
            raise ValueError(f"Unknown backend: {backend}")
        return handler(file_path)

    # ------------------------------------------------------------------
    # Phase 3: Pre-checks and routing
    # ------------------------------------------------------------------

    def _choose_backend(self, ext: str) -> str:
        """Choose the effective backend based on file extension and config."""
        if ext in self._office_extensions and self.preferred_backend_for_office:
            logger.info("Office format detected (%s), using %s backend", ext, self.preferred_backend_for_office)
            return self.preferred_backend_for_office
        return self.backend

    def _precheck_file_size(self, file_path: Path) -> bool:
        """Check if file size is within limits."""
        size_mb = file_path.stat().st_size / (1024 * 1024)
        if size_mb > self.max_file_size_mb:
            logger.error("File too large: %.1f MB (limit: %d MB)", size_mb, self.max_file_size_mb)
            return False
        return True

    def _precheck_page_count(self, file_path: Path) -> bool:
        """Check if page count is within limits (PDF only)."""
        if file_path.suffix.lower() != ".pdf":
            return True
        try:
            import fitz
            doc = fitz.open(str(file_path))
            pages = len(doc)
            doc.close()
            if pages > self.max_pages:
                logger.error("PDF has %d pages (limit: %d)", pages, self.max_pages)
                return False
            return True
        except ImportError:
            logger.debug("PyMuPDF not available for page count check")
            return True
        except Exception:
            logger.debug("Could not check page count for %s", file_path)
            return True

    def _try_fallback(self, file_path: Path, failed_backend: str) -> ConversionResult | None:
        """Try remaining backends in the fallback chain."""
        try:
            idx = self._fallback_chain.index(failed_backend)
        except ValueError:
            idx = -1

        for i in range(idx + 1, len(self._fallback_chain)):
            next_backend = self._fallback_chain[i]
            if next_backend == failed_backend:
                continue
            try:
                logger.info("Fallback: trying %s for %s", next_backend, file_path.name)
                result = self._dispatch_with_backend(file_path, next_backend)
                if result is not None:
                    result.metadata["fallback_from"] = failed_backend
                    result.metadata["fallback_to"] = next_backend
                    logger.info("Fallback succeeded: %s -> %s", failed_backend, next_backend)
                    return result
            except Exception:
                logger.debug("Fallback %s also failed for %s", next_backend, file_path.name)
                continue

        logger.warning("All fallback backends exhausted for %s", file_path.name)
        return None

    @staticmethod
    def _extract_tables_from_markdown(markdown: str) -> list[dict[str, Any]]:
        """Extract Markdown tables and convert to structured dicts."""
        from smartlit.structured_output import MarkdownTableParser
        parser = MarkdownTableParser()
        tables = parser.parse_tables(markdown)
        return [
            {"headers": t.headers, "rows": t.rows, "source": "markdown"}
            for t in tables
        ]

    # ------------------------------------------------------------------
    # MinerU Cloud Agent API (no token)
    # ------------------------------------------------------------------

    def _convert_cloud_agent(self, file_path: Path) -> ConversionResult:
        """MinerU Agent API — no token, direct file upload."""
        self._require_cloud_upload()
        import requests

        base_url = f"{self.api_base_url}/v1/agent"
        file_name = file_path.name

        # Step 1: Get signed upload URL
        payload = {
            "file_name": file_name,
            "language": self.language,
            "enable_table": True,
            "is_ocr": self.enable_ocr,
            "enable_formula": self.enable_formula,
        }
        logger.info("[cloud_agent] Requesting upload URL...")
        resp = requests.post(f"{base_url}/parse/file", json=payload, timeout=30)
        body = resp.json()
        if body.get("code") != 0:
            raise RuntimeError(f"Agent API error: {body.get('msg', body)}")

        task_id = body["data"]["task_id"]
        file_url = body["data"]["file_url"]
        logger.info("[cloud_agent] Task created: %s", task_id)

        # Step 2: Upload file
        with open(file_path, "rb") as fh:
            put_resp = requests.put(file_url, data=fh, timeout=120)
        if put_resp.status_code not in (200, 201):
            raise RuntimeError(f"File upload failed: HTTP {put_resp.status_code}")

        # Step 3: Poll for result
        md_content = self._poll_agent(base_url, task_id)
        return ConversionResult(
            markdown=md_content,
            metadata={"backend": "cloud_agent", "task_id": task_id, "source": str(file_path)},
        )

    def _poll_agent(self, base_url: str, task_id: str) -> str:
        """Poll Agent API until task completes."""
        import requests

        start = time.time()
        while time.time() - start < self.poll_timeout:
            resp = requests.get(f"{base_url}/parse/{task_id}", timeout=30)
            body = resp.json()
            state = body["data"]["state"]
            elapsed = int(time.time() - start)

            if state == "done":
                md_url = body["data"]["markdown_url"]
                logger.info("[%ds] Agent parse complete, downloading...", elapsed)
                return requests.get(md_url, timeout=60).text

            if state == "failed":
                raise RuntimeError(f"Agent parse failed: {body['data'].get('err_msg', 'unknown')}")

            logger.info("[%ds] Agent: %s...", elapsed, state)
            time.sleep(self.poll_interval)

        raise TimeoutError(f"Agent polling timed out ({self.poll_timeout}s)")

    # ------------------------------------------------------------------
    # MinerU Cloud v4 API (token required)
    # ------------------------------------------------------------------

    def _convert_cloud_v4(self, file_path: Path) -> ConversionResult:
        """MinerU v4 API — token required, supports URL-based submission.

        For local files, uploads to a temporary URL via the Agent API's
        signed-URL mechanism first, then submits to v4.
        """
        self._require_cloud_upload()
        import requests

        if not self.api_token:
            raise RuntimeError(
                "MinerU v4 API requires a token. Set api_token or MINERU_API_TOKEN env var."
            )

        base_url = f"{self.api_base_url}/v4"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_token}",
        }

        # Upload file to get a temporary URL via Agent API
        logger.info("[cloud_v4] Uploading file for URL...")
        upload_url = self._upload_for_url(file_path)

        # Submit to v4 extract task
        payload = {
            "url": upload_url,
            "model_version": self.model_version,
            "is_ocr": self.enable_ocr,
            "enable_formula": self.enable_formula,
            "enable_table": True,
            "language": self.language,
        }
        logger.info("[cloud_v4] Submitting extract task (model=%s)...", self.model_version)
        resp = requests.post(f"{base_url}/extract/task", headers=headers, json=payload, timeout=30)
        body = resp.json()
        if resp.status_code != 200:
            raise RuntimeError(f"v4 API error: {body}")

        task_id = body["data"]["task_id"]
        logger.info("[cloud_v4] Task created: %s", task_id)

        # Poll for result
        return self._poll_v4(base_url, headers, task_id, file_path)

    def _upload_for_url(self, file_path: Path) -> str:
        """Upload a local file via Agent API and return its download URL."""
        self._require_cloud_upload()
        import requests

        agent_url = f"{self.api_base_url}/v1/agent"
        payload = {"file_name": file_path.name, "language": self.language}
        resp = requests.post(f"{agent_url}/parse/file", json=payload, timeout=30)
        body = resp.json()
        if body.get("code") != 0:
            raise RuntimeError(f"Upload URL request failed: {body.get('msg')}")

        file_url = body["data"]["file_url"]
        with open(file_path, "rb") as fh:
            put_resp = requests.put(file_url, data=fh, timeout=120)
        if put_resp.status_code not in (200, 201):
            raise RuntimeError(f"Upload failed: HTTP {put_resp.status_code}")

        return file_url

    def _poll_v4(self, base_url: str, headers: dict, task_id: str, file_path: Path) -> ConversionResult:
        """Poll v4 API until task completes, then download ZIP result."""
        import requests

        start = time.time()
        while time.time() - start < self.poll_timeout:
            resp = requests.get(f"{base_url}/extract/task/{task_id}", headers=headers, timeout=30)
            body = resp.json()
            state = body["data"]["state"]
            elapsed = int(time.time() - start)

            if state == "done":
                zip_url = body["data"].get("full_zip_url") or body["data"].get("download_url")
                if not zip_url:
                    # Some responses return markdown directly
                    md_content = body["data"].get("markdown", "")
                    if md_content:
                        return ConversionResult(markdown=md_content, metadata={
                            "backend": "cloud_v4", "task_id": task_id, "model": self.model_version,
                        })
                    raise RuntimeError("v4 done but no download URL or markdown in response")

                logger.info("[%ds] v4 parse complete, downloading ZIP...", elapsed)
                return self._download_v4_zip(zip_url, task_id)

            if state == "failed":
                raise RuntimeError(f"v4 parse failed: {body['data'].get('err_msg', 'unknown')}")

            logger.info("[%ds] v4: %s...", elapsed, state)
            time.sleep(self.poll_interval)

        raise TimeoutError(f"v4 polling timed out ({self.poll_timeout}s)")

    def _download_v4_zip(self, zip_url: str, task_id: str) -> ConversionResult:
        """Download and extract a v4 result ZIP."""
        import requests
        import zipfile
        import io

        resp = requests.get(zip_url, timeout=120)
        resp.raise_for_status()

        zip_data = io.BytesIO(resp.content)
        md_content = ""
        metadata: dict[str, Any] = {"backend": "cloud_v4", "task_id": task_id}
        images: list[dict] = []
        tables: list[dict] = []

        with zipfile.ZipFile(zip_data) as zf:
            for name in zf.namelist():
                lower = name.lower()
                if lower.endswith(".md"):
                    md_content = zf.read(name).decode("utf-8", errors="replace")
                elif lower.endswith(".json") and "content_list" in lower:
                    try:
                        cl = json.loads(zf.read(name))
                        tables = [e for e in cl if e.get("type") == "table"]
                    except Exception:
                        pass
                elif lower.endswith((".png", ".jpg", ".jpeg")):
                    images.append({"name": name, "in_zip": True})

        return ConversionResult(markdown=md_content, metadata=metadata, images=images, tables=tables)

    # ------------------------------------------------------------------
    # MinerU Local CLI
    # ------------------------------------------------------------------

    def _convert_local_cli(self, file_path: Path) -> ConversionResult:
        """MinerU local CLI via subprocess (magic-pdf command)."""
        task_output = self.output_dir / file_path.stem
        task_output.mkdir(parents=True, exist_ok=True)

        cmd = [
            self.local_cli_path,
            "-p", str(file_path),
            "-o", str(task_output),
            "-b", self.local_backend,
            "-m", "auto",
        ]
        logger.info("[local_cli] Running: %s", " ".join(cmd))

        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=600,
            encoding="utf-8", errors="replace",
        )
        if result.returncode != 0:
            raise RuntimeError(f"MinerU CLI failed (exit {result.returncode}): {result.stderr[:500]}")

        # Read markdown output
        md_files = list(task_output.rglob("*.md"))
        content = md_files[0].read_text(encoding="utf-8") if md_files else ""

        metadata: dict[str, Any] = {"backend": "local_cli", "local_backend": self.local_backend}
        middle_files = list(task_output.rglob("*_middle.json"))
        if middle_files:
            with open(middle_files[0], encoding="utf-8") as f:
                middle = json.load(f)
            metadata["pages"] = len(middle.get("pdf_info", []))

        images: list[dict] = []
        images_dir = task_output / "images"
        if images_dir.exists():
            images = [{"path": str(img), "name": img.name} for img in images_dir.iterdir()]

        tables: list[dict] = []
        cl_files = list(task_output.rglob("*_content_list.json"))
        if cl_files:
            with open(cl_files[0], encoding="utf-8") as f:
                content_list = json.load(f)
            tables = [e for e in content_list if e.get("type") == "table"]

        return ConversionResult(markdown=content, metadata=metadata, images=images, tables=tables)

    # ------------------------------------------------------------------
    # MinerU Local Python API
    # ------------------------------------------------------------------

    def _convert_local_python(self, file_path: Path) -> ConversionResult:
        """MinerU Python API (magic_pdf package)."""
        try:
            from magic_pdf.data.data_reader_writer import FileBasedDataWriter, FileBasedDataReader
            from magic_pdf.pipe.UNIPipe import UNIPipe
            from magic_pdf.pipe.OCRPipe import OCRPipe
            from magic_pdf.pipe.TXTPipe import TXTPipe
        except ImportError:
            raise ImportError(
                "MinerU Python API requires the 'magic-pdf' package. "
                "Install with: pip install magic-pdf[full]"
            )

        image_dir = str(self.output_dir / f"{file_path.stem}_images")
        os.makedirs(image_dir, exist_ok=True)

        image_writer = FileBasedDataWriter(image_dir)
        reader = FileBasedDataReader("")

        pdf_bytes = reader.read(str(file_path))
        logger.info("[local_python] Read %d bytes from %s", len(pdf_bytes), file_path.name)

        # Choose pipe based on settings
        if self.enable_ocr:
            pipe = OCRPipe(pdf_bytes, [], image_writer)
        else:
            pipe = UNIPipe(pdf_bytes, [], image_writer, is_debug=False)

        pipe.pipe_classify()
        pipe.pipe_analyze()
        pipe.pipe_parse()

        md_content = pipe.pipe_mk_markdown(image_dir, drop_mode="none")

        metadata: dict[str, Any] = {
            "backend": "local_python",
            "mode": "ocr" if self.enable_ocr else "text",
        }
        return ConversionResult(markdown=md_content, metadata=metadata)

    # ------------------------------------------------------------------
    # Microsoft markitdown
    # ------------------------------------------------------------------

    def _convert_markitdown(self, file_path: Path) -> ConversionResult:
        """Convert using Microsoft markitdown library."""
        try:
            from markitdown import MarkItDown
        except ImportError:
            raise ImportError(
                "markitdown backend requires the 'markitdown' package. "
                "Install with: pip install 'markitdown[pdf,docx]>=0.1.10,<0.2'"
            )

        mtd = MarkItDown(enable_plugins=False)
        result = mtd.convert_local(file_path)

        md_content = result.text_content if hasattr(result, "text_content") else str(result)

        # Phase 3: Extract tables from Markdown output
        tables = self._extract_tables_from_markdown(md_content)

        return ConversionResult(
            markdown=md_content,
            metadata={"backend": "markitdown", "source": str(file_path)},
            tables=tables,
        )

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    @classmethod
    def available_backends(cls) -> list[str]:
        """Return list of backends whose dependencies are installed."""
        available: list[str] = []
        # cloud_agent and cloud_v4 only need requests
        try:
            import requests
            available.extend(["cloud_agent", "cloud_v4"])
        except ImportError:
            pass
        # local_cli needs magic-pdf CLI in PATH
        import shutil
        if shutil.which("magic-pdf"):
            available.append("local_cli")
        # local_python needs magic_pdf package
        try:
            import magic_pdf  # noqa: F401
            available.append("local_python")
        except ImportError:
            pass
        # markitdown
        try:
            import markitdown  # noqa: F401
            available.append("markitdown")
        except ImportError:
            pass
        return available
