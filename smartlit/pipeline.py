"""Pipeline orchestrator for SmartLit.

Orchestrates the full literature processing pipeline:
    scan -> dedup -> PDF parse -> AI extract -> Obsidian save.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smartlit.ai_engine import AIEngine
from smartlit.config import SmartLitConfig
from smartlit.db import Database
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.obsidian_output import ObsidianWriter
from smartlit.pdf_processor import PDFProcessor
from smartlit.scanner import DocumentScanner
from smartlit.utils.hashing import file_sha256, generate_file_id
from smartlit.utils.logger import setup_logger
from smartlit.utils.validators import validate_citation_format

logger = setup_logger("smartlit.pipeline")


@dataclass
class PipelineStats:
    """Collects statistics for a single pipeline run."""

    scanned: int = 0
    new_files: int = 0
    skipped_duplicates: int = 0
    processed: int = 0
    failed: int = 0
    notes_generated: int = 0


class Pipeline:
    """Orchestrates: scan -> dedup -> PDF parse -> AI extract -> Obsidian save."""

    def __init__(
        self,
        scan_dir: str | None = None,
        vault_path: str | None = None,
        db_path: str = "smartlit.db",
        output_dir: str = "parsed_output",
        config: SmartLitConfig | None = None,
    ) -> None:
        self.config = config or SmartLitConfig()
        scan_dir = scan_dir or self.config.scan.scan_dir
        vault_path = vault_path or self.config.obsidian.vault_path

        self.db = Database(db_path)
        self.scanner = DocumentScanner(
            extensions=self.config.scan.file_extensions,
            ignore_patterns=self.config.scan.ignore_patterns,
        )
        self.pdf_processor = PDFProcessor(
            output_dir=output_dir,
            memory_limit_mb=self.config.mineru.memory_limit_mb,
            backend=self.config.mineru.backend,
            api_token=self.config.mineru.api_token,
            api_token_env=self.config.mineru.api_token_env,
            api_base_url=self.config.mineru.api_base_url,
            model_version=self.config.mineru.model_version,
            language=self.config.mineru.language,
            poll_timeout=self.config.mineru.poll_timeout,
            poll_interval=self.config.mineru.poll_interval,
            enable_ocr=self.config.mineru.enable_ocr,
            enable_formula=self.config.mineru.enable_formula,
            local_cli_path=self.config.mineru.local_cli_path,
            local_backend=self.config.mineru.local_backend,
        )
        self.ai_engine = AIEngine(
            model=self.config.ai.model,
            api_base=self.config.ai.api_base,
            api_key_env=self.config.ai.api_key_env,
            temperature=self.config.ai.temperature,
            max_retries=self.config.ai.max_retries,
            timeout_seconds=self.config.ai.timeout_seconds,
        )
        self.obsidian_writer = ObsidianWriter(
            vault_path=vault_path,
            output_folder=self.config.obsidian.output_folder,
            link_style=self.config.obsidian.link_style,
            add_frontmatter=self.config.obsidian.add_frontmatter,
        )
        self.scan_dir = scan_dir

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def run(self) -> dict[str, Any]:
        """Execute the full pipeline and return run statistics."""
        stats = PipelineStats()

        # Phase 1: Scan
        files = self.scanner.scan(self.scan_dir)
        stats.scanned = len(files)
        if not files:
            return stats.__dict__

        # Phase 2: Dedup + register
        records: list[LiteratureRecord] = []
        for f in files:
            fhash = file_sha256(f)
            if self.db.exists_by_hash(fhash):
                stats.skipped_duplicates += 1
                continue
            record = LiteratureRecord(
                file_id=generate_file_id(f, fhash),
                original_path=f,
                file_hash=fhash,
            )
            self.db.upsert_record(record)
            records.append(record)
            stats.new_files += 1

        # Phase 3-5: Process each new record
        for record in records:
            try:
                self._process_single(record, stats)
            except Exception as e:
                logger.exception("Unhandled error processing %s", record.original_path)
                self.db.update_status(record.file_id, ProcessingStatus.FAILED, str(e))
                stats.failed += 1

        return stats.__dict__

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _process_single(self, record: LiteratureRecord, stats: PipelineStats) -> None:
        """Process a single record through parse -> extract -> save."""

        # PDF parse
        self.db.update_status(record.file_id, ProcessingStatus.PARSING)
        parse_result = self.pdf_processor.process(record.original_path)
        if parse_result is None:
            self.db.update_status(record.file_id, ProcessingStatus.FAILED, "PDF解析失败")
            stats.failed += 1
            return

        record.mineru_output_path = parse_result.raw_path
        self.db.upsert_record(record)

        # AI extract
        self.db.update_status(record.file_id, ProcessingStatus.EXTRACTING)
        source_citations = validate_citation_format(parse_result.content)
        knowledge = self.ai_engine.extract(
            content=parse_result.content,
            granularity=self.config.ai.default_granularity,
            source_citations=source_citations,
        )
        if knowledge is None:
            self.db.update_status(record.file_id, ProcessingStatus.FAILED, "AI提取失败")
            stats.failed += 1
            return

        stats.processed += 1

        # Obsidian save
        self.db.update_status(record.file_id, ProcessingStatus.SAVING)
        note_path = self.obsidian_writer.write(knowledge, record.original_path)
        record.obsidian_note_path = note_path
        record.title = knowledge.title
        record.authors = knowledge.authors
        record.year = knowledge.year
        record.doi = knowledge.doi
        self.db.upsert_record(record)
        self.db.update_status(record.file_id, ProcessingStatus.COMPLETED)
        stats.notes_generated += 1
