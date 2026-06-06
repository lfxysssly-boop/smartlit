"""PDF processing module using MinerU Cloud API.

Supports:
  - MinerU Cloud API (default): No local GPU needed, fast
    - v4 API (token required): Up to 200MB/200 pages, batch support
    - v1 Agent API (no token): Up to 10MB/20 pages, single file
  - Local CLI fallback (subprocess): mineru -p <pdf> -o <dir> -b pipeline
"""
from __future__ import annotations

import json
import time
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smartlit.utils.logger import setup_logger

logger: logging.Logger = setup_logger(__name__)


@dataclass
class ParseResult:
    """Structured result from MinerU PDF parsing."""
    content: str
    metadata: dict[str, Any]
    images: list[dict[str, Any]] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    raw_path: Path | None = None


class PDFProcessor:
    """Process PDF files via MinerU and return structured results."""

    def __init__(
        self,
        output_dir: Path | str = "parsed_output",
        memory_limit_mb: int = 4096,
        backend: str = "cloud_agent",
        api_token: str | None = None,
        language: str = "ch",
        poll_timeout: int = 300,
        poll_interval: int = 5,
    ) -> None:
        """
        Args:
            output_dir: Directory for parsed output files.
            memory_limit_mb: Memory limit for local CLI mode.
            backend: Parsing backend.
                - "cloud_agent": MinerU Agent API (no token, 10MB/20 pages)
                - "cloud_v4": MinerU v4 API (token required, 200MB/200 pages)
                - "local_cli": Local MinerU CLI via subprocess
            api_token: MinerU API token (required for cloud_v4).
            language: OCR language hint ("ch", "en", etc.)
            poll_timeout: Max seconds to wait for cloud API result.
            poll_interval: Seconds between poll attempts.
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.memory_limit_mb = memory_limit_mb
        self.backend = backend
        self.api_token = api_token
        self.language = language
        self.poll_timeout = poll_timeout
        self.poll_interval = poll_interval

    def process(self, pdf_path: Path) -> ParseResult | None:
        """Parse a PDF file and return a ParseResult, or None on failure."""
        try:
            logger.info("Parsing: %s (backend=%s)", pdf_path.name, self.backend)
            raw = self._run_mineru(pdf_path)
            result = self._parse_output(raw)

            # Persist raw output
            output_file = self.output_dir / f"{pdf_path.stem}.json"
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(raw, f, ensure_ascii=False, indent=2)
            result.raw_path = output_file

            logger.info("Parse complete: %s (%d chars)", pdf_path.name, len(result.content))
            return result
        except Exception:
            logger.exception("Failed to process PDF: %s", pdf_path)
            return None

    def _run_mineru(self, pdf_path: Path) -> dict:
        """Route to the appropriate backend."""
        if self.backend == "cloud_agent":
            return self._run_cloud_api(pdf_path, use_token=False)
        elif self.backend == "cloud_v4":
            return self._run_cloud_api(pdf_path, use_token=True)
        elif self.backend == "local_cli":
            return self._run_local_cli(pdf_path)
        else:
            raise ValueError(f"Unknown backend: {self.backend}")

    def _run_cloud_api(self, pdf_path: Path, use_token: bool = False) -> dict:
        """Parse PDF via MinerU Cloud API (Agent or v4)."""
        import requests

        if use_token:
            return self._run_cloud_v4(pdf_path)
        return self._run_cloud_agent(pdf_path)

    def _run_cloud_agent(self, pdf_path: Path) -> dict:
        """Parse PDF via MinerU Agent API (no token, 10MB/20 pages)."""
        import requests

        base_url = "https://mineru.net/api/v1/agent"
        file_name = pdf_path.name

        # Step 1: Get signed upload URL
        data = {
            "file_name": file_name,
            "language": self.language,
            "enable_table": True,
            "is_ocr": False,
            "enable_formula": True,
        }
        logger.info("Requesting upload URL...")
        resp = requests.post(f"{base_url}/parse/file", json=data, timeout=30)
        result = resp.json()
        if result["code"] != 0:
            raise RuntimeError(f"MinerU Agent API error: {result['msg']}")

        task_id = result["data"]["task_id"]
        file_url = result["data"]["file_url"]
        logger.info("Task created: %s", task_id)

        # Step 2: Upload file
        logger.info("Uploading file...")
        with open(pdf_path, "rb") as f:
            put_resp = requests.put(file_url, data=f, timeout=120)
        if put_resp.status_code not in (200, 201):
            raise RuntimeError(f"File upload failed: HTTP {put_resp.status_code}")

        # Step 3: Poll for result
        try:
            return self._poll_agent_result(base_url, task_id)
        except RuntimeError as e:
            if "page count exceeds" in str(e):
                logger.info("PDF exceeds 20 pages, switching to chunked mode...")
                # Get page count from PDF
                import pypdf
                with open(pdf_path, "rb") as f:
                    reader = pypdf.PdfReader(f)
                    total_pages = len(reader.pages)
                return self._run_cloud_agent_chunked(pdf_path, total_pages)
            raise

    def _run_cloud_agent_chunked(self, pdf_path: Path, total_pages: int) -> dict:
        """Process large PDFs in 20-page chunks via Agent API."""
        import requests

        all_content = []
        chunk_size = 20
        for start in range(1, total_pages + 1, chunk_size):
            end = min(start + chunk_size - 1, total_pages)
            page_range = f"{start}-{end}"
            logger.info("Processing pages %s...", page_range)

            base_url = "https://mineru.net/api/v1/agent"
            data = {
                "file_name": pdf_path.name,
                "language": self.language,
                "enable_table": True,
                "is_ocr": False,
                "enable_formula": True,
                "page_range": page_range,
            }
            resp = requests.post(f"{base_url}/parse/file", json=data, timeout=30)
            result = resp.json()
            if result["code"] != 0:
                raise RuntimeError(f"MinerU Agent API error: {result['msg']}")

            task_id = result["data"]["task_id"]
            file_url = result["data"]["file_url"]

            with open(pdf_path, "rb") as f:
                requests.put(file_url, data=f, timeout=120)

            chunk_result = self._poll_agent_result(base_url, task_id)
            all_content.append(chunk_result["content"])

        return {
            "content": "\n\n".join(all_content),
            "metadata": {"source_file": str(pdf_path), "total_pages": total_pages},
            "images": [],
            "tables": [],
        }

    def _run_cloud_v4(self, pdf_path: Path) -> dict:
        """Parse PDF via MinerU v4 API (token required, 200MB/200 pages).

        Note: v4 API requires the file to be accessible via URL.
        For local files, you need to upload to a public URL first,
        or use the v1 Agent API which supports direct upload.
        """
        import requests

        if not self.api_token:
            raise RuntimeError("MinerU v4 API requires an API token. Set api_token parameter.")

        base_url = "https://mineru.net/api/v4"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_token}",
        }

        # v4 requires URL-based submission
        # For local files, we'd need to upload to a temp URL first
        raise NotImplementedError(
            "v4 API requires file URL. For local files, use backend='cloud_agent' "
            "or upload to a public URL first."
        )

    def _poll_agent_result(self, base_url: str, task_id: str) -> dict:
        """Poll Agent API until task completes."""
        import requests

        start = time.time()
        while time.time() - start < self.poll_timeout:
            resp = requests.get(f"{base_url}/parse/{task_id}", timeout=30)
            result = resp.json()
            state = result["data"]["state"]
            elapsed = int(time.time() - start)

            if state == "done":
                md_url = result["data"]["markdown_url"]
                logger.info("[%ds] Parse complete, downloading...", elapsed)
                md_resp = requests.get(md_url, timeout=60)
                content = md_resp.text

                # Save markdown to file
                md_path = self.output_dir / f"{task_id}.md"
                md_path.write_text(content, encoding="utf-8")

                return {
                    "content": content,
                    "metadata": {"source_file": str(base_url), "task_id": task_id},
                    "images": [],
                    "tables": [],
                }

            if state == "failed":
                err = result["data"].get("err_msg", "unknown error")
                raise RuntimeError(f"MinerU parsing failed: {err}")

            logger.info("[%ds] %s...", elapsed, state)
            time.sleep(self.poll_interval)

        raise TimeoutError(f"MinerU polling timed out ({self.poll_timeout}s)")

    def _run_local_cli(self, pdf_path: Path) -> dict:
        """Execute MinerU local CLI via subprocess."""
        import subprocess

        task_output = self.output_dir / pdf_path.stem
        task_output.mkdir(parents=True, exist_ok=True)

        cmd = ["mineru", "-p", str(pdf_path), "-o", str(task_output), "-b", "pipeline"]
        logger.info("Running: %s", " ".join(cmd))

        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=300,
            encoding="utf-8", errors="replace",
        )
        if result.returncode != 0:
            raise RuntimeError(f"MinerU CLI failed (exit {result.returncode}): {result.stderr[:500]}")

        # Read outputs
        md_files = list(task_output.rglob("*.md"))
        content = md_files[0].read_text(encoding="utf-8") if md_files else ""

        metadata: dict = {}
        middle_files = list(task_output.rglob("*_middle.json"))
        if middle_files:
            with open(middle_files[0], encoding="utf-8") as f:
                middle = json.load(f)
            metadata = {"pages": len(middle.get("pdf_info", []))}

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

        return {"content": content, "metadata": metadata, "images": images, "tables": tables}

    @staticmethod
    def _parse_output(raw: dict) -> ParseResult:
        """Convert raw MinerU output dict into a ParseResult."""
        return ParseResult(
            content=raw.get("content", ""),
            metadata=raw.get("metadata", {}),
            images=raw.get("images", []),
            tables=raw.get("tables", []),
        )
