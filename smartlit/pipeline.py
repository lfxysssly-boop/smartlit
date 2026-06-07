"""Pipeline orchestrator for SmartLit (Phase 2.1 enhanced).

Orchestrates the full literature processing pipeline:
    scan -> dedup -> format convert -> quality validate -> PDF clean
    -> PDF parse -> AI extract -> Obsidian save.
"""
from __future__ import annotations

import gc
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from smartlit.ai_engine import AIEngine
from smartlit.config import SmartLitConfig
from smartlit.conversion_report import (
    AnomalyLevel,
    ConversionReportManager,
    ConversionStatus,
)
from smartlit.db import Database
from smartlit.format_converter import FormatConverter
from smartlit.image_converter import ImageConverter
from smartlit.language_detector import LanguageDetector
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.obsidian_output import ObsidianWriter
from smartlit.pdf_cleaner import PDFCleaner
from smartlit.pdf_processor import PDFProcessor
from smartlit.prompt_manager import PromptManager
from smartlit.quality_validator import QualityValidator
from smartlit.scanner import DocumentScanner
from smartlit.utils.hashing import file_sha256, generate_file_id
from smartlit.classifier import DocumentClassifier
from smartlit.sync import SyncManager
from smartlit.utils.logger import setup_logger
from smartlit.utils.validators import validate_citation_format

logger = setup_logger("smartlit.pipeline")

# Optional rich progress bar
try:
    from rich.progress import Progress, BarColumn, TextColumn, TimeRemainingColumn
    _HAS_RICH = True
except ImportError:
    _HAS_RICH = False


@dataclass
class PipelineStats:
    """Collects statistics for a single pipeline run."""

    scanned: int = 0
    new_files: int = 0
    skipped_duplicates: int = 0
    skipped_completed: int = 0
    retried_failed: int = 0
    processed: int = 0
    failed: int = 0
    notes_generated: int = 0
    batches_processed: int = 0
    # Phase 2.1 stats
    converted: int = 0
    validation_failed: int = 0
    cleaning_performed: int = 0
    password_removed: int = 0
    needs_manual: int = 0
    # Phase 4 stats
    classified: int = 0
    classification_failed: int = 0
    synced: int = 0
    sync_failed: int = 0


class Pipeline:
    """Orchestrates: scan -> dedup -> convert -> validate -> clean -> parse -> extract -> save."""

    def __init__(
        self,
        scan_dir: str | None = None,
        vault_path: str | None = None,
        db_path: str = "smartlit.db",
        output_dir: str = "parsed_output",
        config: SmartLitConfig | None = None,
        batch_size: int = 0,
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
            auto_fallback=self.config.mineru.auto_fallback,
            preferred_backend_for_office=self.config.mineru.preferred_backend_for_office,
            max_pages=self.config.mineru.max_pages,
            max_file_size_mb=self.config.mineru.max_file_size_mb,
        )
        # Phase 3: Language detector
        self.language_detector = LanguageDetector(config=self.config.language_detector)
        self.prompt_manager = PromptManager(
            template_dir=self.config.obsidian.template_dir or "prompts"
        )
        self.ai_engine = AIEngine(
            model=self.config.ai.model,
            api_base=self.config.ai.api_base,
            api_key_env=self.config.ai.api_key_env,
            temperature=self.config.ai.temperature,
            max_retries=self.config.ai.max_retries,
            timeout_seconds=self.config.ai.timeout_seconds,
            prompt_manager=self.prompt_manager,
            default_template=self.config.ai.default_template,
        )
        self.obsidian_writer = ObsidianWriter(
            vault_path=vault_path,
            output_folder=self.config.obsidian.output_folder,
            link_style=self.config.obsidian.link_style,
            add_frontmatter=self.config.obsidian.add_frontmatter,
            template_dir=self.config.obsidian.template_dir,
            update_existing=self.config.obsidian.update_existing,
        )

        # Phase 4: Classifier
        self.classifier = DocumentClassifier(
            config=self.config.classifier,
            model=self.config.ai.model,
            api_base=self.config.ai.api_base,
            api_key_env=self.config.ai.api_key_env,
        )

        # Phase 4: Sync manager
        self.sync_manager = SyncManager(self.config)
        # Phase 2.1: New components
        self.format_converter = FormatConverter(config=self.config.converter)
        self.quality_validator = QualityValidator(config=self.config.validation)
        self.pdf_cleaner = PDFCleaner(config=self.config.cleaner)
        self.image_converter = ImageConverter(config=self.config.image_converter)
        self.report_manager = ConversionReportManager(
            output_dir=self.config.report.output_dir,
        )

        self.scan_dir = scan_dir
        self.max_concurrent = self.config.ai.max_concurrent
        self.batch_size = batch_size

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(
        self,
        resume: bool = False,
        retry_failed: bool = False,
    ) -> dict[str, Any]:
        """Execute the full pipeline and return run statistics."""
        stats = PipelineStats()

        if retry_failed:
            records = self.db.get_failed_records()
            stats.retried_failed = len(records)
            if records:
                self._process_concurrent(records, stats)
            if self.config.report.save_summary:
                self.report_manager.save_summary()
            return stats.__dict__

        # Scan for new files
        logger.info("Scanning %s ...", self.scan_dir)
        files = self.scanner.scan(self.scan_dir)
        stats.scanned = len(files)

        # Dedup and register
        records = []
        for file_path in files:
            fhash = file_sha256(file_path)
            if self.db.exists_by_hash(fhash):
                stats.skipped_duplicates += 1
                continue

            record = LiteratureRecord(
                file_id=generate_file_id(file_path, fhash),
                original_path=str(file_path),
                file_hash=fhash,
                title=file_path.stem,
            )
            self.db.upsert_record(record)
            records.append(record)
            stats.new_files += 1

        if not records:
            logger.info("No new files to process.")
            return stats.__dict__

        # Process in batches or all at once
        if self.batch_size > 0:
            self._process_with_batches(records, stats)
        else:
            self._process_concurrent(records, stats)

        # Save conversion summary
        if self.config.report.save_summary:
            self.report_manager.save_summary()

        logger.info(
            "Pipeline complete: scanned=%d, new=%d, processed=%d, failed=%d, "
            "converted=%d, validation_failed=%d, needs_manual=%d",
            stats.scanned,
            stats.new_files,
            stats.processed,
            stats.failed,
            stats.converted,
            stats.validation_failed,
            stats.needs_manual,
        )
        return stats.__dict__

    def _process_batches(
        self,
        batches: list[list[LiteratureRecord]],
        stats: PipelineStats,
        total_batches: int,
    ) -> None:
        """Process records in batches with optional progress bar."""
        if _HAS_RICH:
            self._process_batches_with_progress(batches, stats, total_batches)
        else:
            self._process_batches_simple(batches, stats, total_batches)

    def _process_batches_simple(
        self,
        batches: list[list[LiteratureRecord]],
        stats: PipelineStats,
        total_batches: int,
    ) -> None:
        """Process batches without rich progress bar."""
        for idx, batch in enumerate(batches, 1):
            logger.info("Processing batch %d/%d (%d records)", idx, total_batches, len(batch))
            self._process_concurrent(batch, stats)
            stats.batches_processed += 1
            gc.collect()

    def _process_batches_with_progress(
        self,
        batches: list[list[LiteratureRecord]],
        stats: PipelineStats,
        total_batches: int,
    ) -> None:
        """Process batches with rich progress bar."""
        with Progress(
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TextColumn("({task.completed}/{task.total})"),
            TimeRemainingColumn(),
        ) as progress:
            task = progress.add_task("Processing batches", total=total_batches)
            for idx, batch in enumerate(batches, 1):
                progress.update(task, description="Batch %d/%d" % (idx, total_batches))
                self._process_concurrent(batch, stats)
                stats.batches_processed += 1
                progress.advance(task)
                gc.collect()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _process_single(self, record: LiteratureRecord, stats: PipelineStats) -> None:
        """Process a single record through the full pipeline.

        Flow: convert -> validate -> clean -> parse -> extract -> save
        """
        pdf_path = Path(record.original_path)
        ext = pdf_path.suffix.lower()
        start_time = time.monotonic()

        # Create conversion report
        report = self.report_manager.create_report(
            file_id=record.file_id,
            original_path=record.original_path,
            original_format=ext,
        )

        # --- Stage 1: Format conversion (for non-PDF files) ---
        if ext != ".pdf":
            pdf_path = self._stage_convert(record, pdf_path, report, stats)
            if pdf_path is None:
                self._finalize_failed(record, report, stats, "Format conversion failed")
                return

        # --- Stage 2: Quality validation (only for converted files) ---
        if ext != ".pdf":
            valid = self._stage_validate(pdf_path, report, stats)
            if not valid:
                self._finalize_failed(record, report, stats, "Quality validation failed")
                return

        # --- Stage 3: PDF cleaning ---
        cleaned_path = self._stage_clean(pdf_path, report, stats)
        if cleaned_path is not None:
            pdf_path = cleaned_path

        # --- Stage 3.5: Language/OCR detection (Phase 3) ---
        detection = self.language_detector.detect(pdf_path)
        if self.config.mineru.auto_detect_language:
            logger.info("Language detected: %s (confidence=%.2f, needs_ocr=%s)",
                        detection.language, detection.confidence, detection.needs_ocr)
            self.pdf_processor._converter.language = detection.language
        if self.config.mineru.auto_detect_ocr and detection.needs_ocr:
            logger.info("OCR auto-enabled for %s (chars_per_page=%.1f)",
                        pdf_path.name, detection.chars_per_page)
            self.pdf_processor._converter.enable_ocr = True

        # --- Stage 4: PDF parse ---
        self.db.update_status(record.file_id, ProcessingStatus.PARSING)
        parse_result = self.pdf_processor.process(str(pdf_path))
        if parse_result is None:
            report.add_anomaly(
                AnomalyLevel.ERROR, "parsing", "PDF parsing failed"
            )
            self._finalize_failed(record, report, stats, "PDF parsing failed")
            return

        record.mineru_output_path = parse_result.raw_path
        self.db.upsert_record(record)

        # --- Stage 5: AI extract ---
        self.db.update_status(record.file_id, ProcessingStatus.EXTRACTING)
        source_citations = validate_citation_format(parse_result.content)
        knowledge = self.ai_engine.extract(
            content=parse_result.content,
            granularity=self.config.ai.default_granularity,
            source_citations=source_citations,
            file_id=record.file_id,
            file_path=record.original_path,
            title=record.title,
            authors=record.authors if record.authors else None,
            year=record.year,
        )
        if knowledge is None:
            report.add_anomaly(
                AnomalyLevel.ERROR, "extraction", "AI extraction failed"
            )
            self._finalize_failed(record, report, stats, "AI extraction failed")
            return

        stats.processed += 1

        # --- Stage 6: Obsidian save ---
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

        # Finalize report
        duration_ms = int((time.monotonic() - start_time) * 1000)
        report.processing_duration_ms = duration_ms
        report.conversion_status = ConversionStatus.SUCCESS
        report.final_path = str(pdf_path)
        try:
            report.final_size_bytes = pdf_path.stat().st_size
        except Exception:
            pass

        if self.config.report.save_individual:
            self.report_manager.save_report(report)

    def _stage_convert(
        self,
        record: LiteratureRecord,
        pdf_path: Path,
        report: "ConversionReport",
        stats: PipelineStats,
    ) -> Path | None:
        """Run format conversion for non-PDF files."""
        import time as _time

        conv_start = _time.monotonic()
        converted = self.format_converter.convert(pdf_path)
        conv_duration = int((_time.monotonic() - conv_start) * 1000)

        report.conversion_duration_ms = conv_duration

        if converted is None:
            report.conversion_status = ConversionStatus.FAILED
            report.add_anomaly(
                AnomalyLevel.ERROR,
                "conversion",
                "All conversion tiers failed for %s" % pdf_path.suffix,
            )
            stats.failed += 1
            return None

        report.conversion_status = ConversionStatus.DEGRADED
        report.converted_path = str(converted)
        try:
            report.converted_size_bytes = converted.stat().st_size
        except Exception:
            pass
        stats.converted += 1

        return converted

    def _stage_validate(
        self,
        pdf_path: Path,
        report: "ConversionReport",
        stats: PipelineStats,
    ) -> bool:
        """Run quality validation on a PDF."""
        if not self.config.validation.enabled:
            report.validation_passed = True
            return True

        validation_report = self.quality_validator.validate(pdf_path)

        report.validation_passed = validation_report.passed
        report.validation_page_check = validation_report.page_check
        report.validation_size_check = validation_report.size_check
        report.validation_text_check = validation_report.text_check
        report.validation_details = validation_report.details

        if not validation_report.passed:
            for issue in validation_report.issues:
                report.add_anomaly(
                    AnomalyLevel.WARNING, "validation", issue
                )
            stats.validation_failed += 1
            logger.warning("Validation failed for %s: %s", pdf_path, validation_report.issues)
            return False

        return True

    def _stage_clean(
        self,
        pdf_path: Path,
        report: "ConversionReport",
        stats: PipelineStats,
    ) -> Path | None:
        """Run PDF cleaning (password removal, rotation, cropping, blank page removal)."""
        if not self.config.cleaner.enabled:
            return None

        try:
            cleaned = self.pdf_cleaner.clean(pdf_path)
            if cleaned is not None and cleaned != pdf_path:
                report.cleaning_performed = True
                report.metadata_cleaned = self.config.cleaner.remove_metadata
                report.rotation_corrected = self.config.cleaner.rotation_correction
                report.borders_cropped = self.config.cleaner.border_cropping
                report.blank_pages_removed = 0
                stats.cleaning_performed += 1
                logger.info("Cleaned PDF: %s -> %s", pdf_path, cleaned)
                return cleaned
        except Exception:
            logger.debug("PDF cleaning failed for %s, continuing", pdf_path)

        return None

    def _finalize_failed(
        self,
        record: LiteratureRecord,
        report: "ConversionReport",
        stats: PipelineStats,
        reason: str,
    ) -> None:
        """Handle a failed record: update DB, mark report, increment stats."""
        self.db.update_status(record.file_id, ProcessingStatus.FAILED, reason)
        report.conversion_status = ConversionStatus.NEEDS_MANUAL
        stats.failed += 1

        if self.config.report.save_individual:
            self.report_manager.save_report(report)

    def _get_batches(self, records: list) -> list[list]:
        """Split records into batches based on batch_size."""
        if self.batch_size <= 0:
            return [records] if records else []
        return [
            records[i : i + self.batch_size]
            for i in range(0, len(records), self.batch_size)
        ]

    def _process_with_batches(
        self,
        records: list[LiteratureRecord],
        stats: PipelineStats,
    ) -> None:
        """Process records in batches with gc.collect between batches."""
        batches = self._get_batches(records)
        total_batches = len(batches)
        self._process_batches(batches, stats, total_batches)

    def _process_concurrent(
        self,
        records: list[LiteratureRecord],
        stats: PipelineStats,
    ) -> None:
        """Process records concurrently using a thread pool."""
        if not records:
            return

        if self.max_concurrent <= 1 or len(records) == 1:
            for record in records:
                try:
                    self._process_single(record, stats)
                except Exception as e:
                    logger.exception("Unhandled error processing %s", record.original_path)
                    self.db.update_status(record.file_id, ProcessingStatus.FAILED, str(e))
                    stats.failed += 1
            return

        lock = threading.Lock()

        def _worker(record: LiteratureRecord) -> str:
            try:
                self._process_single(record, stats)
                return "ok"
            except Exception as e:
                logger.exception("Unhandled error processing %s", record.original_path)
                self.db.update_status(record.file_id, ProcessingStatus.FAILED, str(e))
                with lock:
                    stats.failed += 1
                return "fail"

        with ThreadPoolExecutor(max_workers=self.max_concurrent) as executor:
            futures = {executor.submit(_worker, rec): rec for rec in records}
            for future in as_completed(futures):
                future.result()
