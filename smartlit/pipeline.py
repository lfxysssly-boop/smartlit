"""Pipeline orchestrator for SmartLit (Phase 2.1 enhanced + P0-12 MemoryPool).

Orchestrates the full literature processing pipeline:
    scan -> dedup -> format convert -> quality validate -> PDF clean
    -> PDF parse -> AI extract -> quality assess -> Obsidian save.
"""
from __future__ import annotations

import threading
import time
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
from smartlit.pdf_processor import PDFProcessor, ParseResult
from smartlit.prompt_manager import PromptManager
from smartlit.quality_validator import QualityValidator
from smartlit.quality import QualityAssessor
from smartlit.scanner import DocumentScanner
from smartlit.utils.hashing import file_sha256, generate_file_id
from smartlit.classifier import DocumentClassifier
from smartlit.vector_store import VectorStore
from smartlit.pipeline_controller import PipelineController, PipelineState
from smartlit.sync import SyncManager
from smartlit.utils.logger import setup_logger
from smartlit.utils.validators import validate_citation_format
from smartlit.memory_pool import MemoryPool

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
    file_results: dict[Path, dict[str, Any]] | None = field(default=None, repr=False)

    def record_file_result(self, path: Path, status: str, **counts: int) -> None:
        if self.file_results is not None:
            self.file_results[path] = {
                "status": status,
                "stats": {
                    "scanned": 1, "processed": 0, "failed": 0, "notes_generated": 0,
                    "skipped_duplicates": 0, **counts,
                },
            }


class Pipeline:
    """Orchestrates: scan -> dedup -> convert -> validate -> clean -> parse -> extract -> save."""

    def __init__(
        self,
        scan_dir: str | None = None,
        vault_path: str | None = None,
        db_path: str | None = None,
        output_dir: str = "parsed_output",
        config: SmartLitConfig | None = None,
        batch_size: int = 0,
        controller: PipelineController | None = None,
    ) -> None:
        self.config = config or SmartLitConfig()
        self.controller = controller or PipelineController()
        db_path = db_path or self.config.database.path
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
            allow_cloud_upload=self.config.mineru.enabled and self.config.mineru.allow_cloud_upload,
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
            max_pages=self.config.mineru.get_effective_limits()[0],
            max_file_size_mb=self.config.mineru.get_effective_limits()[1],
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
            input_format=getattr(self.config.ai, 'input_format', 'auto'),
            prompt_source=getattr(self.config.ai, 'prompt_source', 'file'),
            custom_prompt_path=getattr(self.config.ai, 'custom_prompt_path', None),
            prompt_hybrid_mode=getattr(self.config.ai, 'prompt_hybrid_mode', 'append'),
        )
        self.obsidian_writer = ObsidianWriter(
            vault_path=vault_path,
            output_folder=self.config.obsidian.output_folder,
            link_style=self.config.obsidian.link_style,
            add_frontmatter=self.config.obsidian.add_frontmatter,
            add_source_link=self.config.obsidian.add_source_link,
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
        self.quality_assessor = QualityAssessor()
        self.pdf_cleaner = PDFCleaner(config=self.config.cleaner)
        self.image_converter = ImageConverter(config=self.config.image_converter)
        self.report_manager = ConversionReportManager(
            output_dir=self.config.report.output_dir,
        )

        self.scan_dir = scan_dir
        # One SQLite connection and shared parser state belong to this Pipeline.
        # Keep legacy config readable, but never launch multiple record writers.
        self.max_concurrent = 1
        if self.config.ai.max_concurrent > 1:
            logger.warning("Document processing uses one worker; ai.max_concurrent is capped at 1")

        self.vector_store = VectorStore(
            store_path=self.config.vector_store.path,
            collection_name=self.config.vector_store.collection,
            batch_size=self.config.vector_store.batch_size,
        )
        self.memory_pool = MemoryPool(
            memory_limit_mb=self.config.mineru.memory_limit_mb,
        )
        self._progress_lock = threading.RLock()
        self.progress = self._empty_progress(len(self.db.get_pending_records()))
        self.batch_size = batch_size
        self.is_running = False
        self._run_lock = threading.Lock()

    def _empty_progress(self, total: int = 0) -> dict[str, Any]:
        return {
            "total": total,
            "completed": 0,
            "failed": 0,
            "current_file": None,
            "current_stage": None,
            "stage_started_at": None,
            "started_at": None,
        }

    def _reset_progress(self, total: int = 0) -> None:
        with self._progress_lock:
            self.progress = self._empty_progress(total)
            self.progress["started_at"] = time.time()

    def _update_progress(self, *, stage: str | None = None, current_file: str | None = None, completed_delta: int = 0, failed_delta: int = 0) -> None:
        with self._progress_lock:
            self.progress["current_stage"] = stage or self.progress.get("current_stage")
            if current_file is not None:
                self.progress["current_file"] = current_file
            self.progress["completed"] += completed_delta
            self.progress["failed"] += failed_delta
            self.progress["stage_started_at"] = time.time()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_status(self) -> dict[str, Any]:
        with self._progress_lock:
            activity = self.controller.status()
            state = "idle"
            if self.is_running:
                state = "stopping" if activity.state == PipelineState.STOPPED else activity.state.value
            progress = self.progress
            return {
                "state": state,
                "current_file": Path(activity.current_file).name if activity.current_file else None,
                "progress": {
                    "total": progress["total"],
                    "completed": progress["completed"],
                    "failed": progress["failed"],
                    "pending": max(0, progress["total"] - progress["completed"] - progress["failed"]),
                    "current_stage": (progress["current_stage"] or state) if activity.current_file else state,
                },
            }

    def request_control(self, action: str) -> dict[str, Any] | None:
        commands = {"pause": self.controller.pause, "resume": self.controller.resume, "stop": self.controller.stop}
        with self._progress_lock:
            if not self.is_running or not commands[action]():
                return None
            return self.get_status()

    def run(
        self,
        resume: bool = False,
        retry_failed: bool = False,
        *,
        paths: list[Path] | None = None,
        scan_dir: Path | str | None = None,
        file_results: dict[Path, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Run one job at a time on this Pipeline instance."""
        with self._run_lock:
            return self._run(resume, retry_failed, paths=paths, scan_dir=scan_dir, file_results=file_results)

    def _run(
        self,
        resume: bool,
        retry_failed: bool,
        *,
        paths: list[Path] | None,
        scan_dir: Path | str | None,
        file_results: dict[Path, dict[str, Any]] | None,
    ) -> dict[str, Any]:
        if paths is not None and scan_dir is not None:
            raise ValueError("Choose files or a directory, not both")
        scoped = paths is not None or scan_dir is not None
        if retry_failed and scoped:
            raise ValueError("Scoped retry is not supported")
        stats = PipelineStats(file_results=file_results)
        with self._progress_lock:
            self._reset_progress()
            self.controller.start()
            self.is_running = True

        try:
            if retry_failed:
                records = self.db.get_failed_records()
                stats.retried_failed = len(records)
            elif resume and not scoped:
                records = self.db.get_pending_records()
                stats.scanned = len(records)
            else:
                if paths is None:
                    target = Path(scan_dir or self.scan_dir).expanduser()
                    logger.info("Scanning %s ...", target)
                    paths = self.scanner.scan(target)
                stats.scanned = len(paths)
                records = self._register_files(paths, stats, resume=resume)

            with self._progress_lock:
                self.progress["total"] = len(records)
            if records and not self.controller.should_stop():
                if self.batch_size > 0 and not retry_failed:
                    self._process_with_batches(records, stats)
                else:
                    self._process_concurrent(records, stats)
            if self.config.report.save_summary:
                self.report_manager.save_summary()
        finally:
            with self._progress_lock:
                stopped = self.controller.should_stop()
                self.is_running = False
                self.controller.finish()

        if records:
            logger.info(
                "Pipeline complete: scanned=%d, new=%d, processed=%d, failed=%d, "
                "converted=%d, validation_failed=%d, needs_manual=%d",
                stats.scanned, stats.new_files, stats.processed, stats.failed,
                stats.converted, stats.validation_failed, stats.needs_manual,
            )
        summary = {key: value for key, value in vars(stats).items() if key != "file_results"}
        return {**summary, "stopped": stopped, "memory": self.memory_pool.stats.to_dict()}

    def _register_files(
        self, paths: list[Path], stats: PipelineStats, *, resume: bool
    ) -> list[LiteratureRecord]:
        records = []
        seen: set[str] = set()
        for path in paths:
            path = Path(path).resolve()
            try:
                fhash = file_sha256(path)
            except OSError as exc:
                logger.warning("Cannot read %s: %s", path, exc)
                stats.failed += 1
                stats.record_file_result(path, "failed", failed=1)
                continue
            file_id = generate_file_id(path, fhash)
            if fhash in seen:
                stats.skipped_duplicates += 1
                stats.record_file_result(path, "submitted", skipped_duplicates=1)
                continue
            seen.add(fhash)
            if self.db.exists_by_hash(fhash):
                existing = self.db.get_record(file_id) if resume else None
                if existing and existing.status in {
                    ProcessingStatus.PENDING, ProcessingStatus.SCANNING,
                    ProcessingStatus.PARSING, ProcessingStatus.EXTRACTING,
                    ProcessingStatus.SAVING,
                }:
                    records.append(existing)
                    stats.record_file_result(path, "pending")
                else:
                    stats.skipped_duplicates += 1
                    stats.record_file_result(path, "submitted", skipped_duplicates=1)
                continue
            record = LiteratureRecord(
                file_id=file_id, original_path=path, file_hash=fhash, title=path.stem,
            )
            self.db.upsert_record(record)
            records.append(record)
            stats.new_files += 1
            stats.record_file_result(path, "pending", new_files=1)
        return records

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
        self.memory_pool.record_baseline()
        for idx, batch in enumerate(batches, 1):
            if self.controller.should_stop():
                break
            logger.info("Processing batch %d/%d (%d records)", idx, total_batches, len(batch))
            self._process_concurrent(batch, stats)
            stats.batches_processed += 1
            self.memory_pool.maybe_gc()
            self.memory_pool.record_batch()

    def _process_batches_with_progress(
        self,
        batches: list[list[LiteratureRecord]],
        stats: PipelineStats,
        total_batches: int,
    ) -> None:
        """Process batches with rich progress bar."""
        self.memory_pool.record_baseline()
        with Progress(
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TextColumn("({task.completed}/{task.total})"),
            TimeRemainingColumn(),
        ) as progress:
            task = progress.add_task("Processing batches", total=total_batches)
            for idx, batch in enumerate(batches, 1):
                if self.controller.should_stop():
                    break
                progress.update(task, description="Batch %d/%d" % (idx, total_batches))
                self._process_concurrent(batch, stats)
                stats.batches_processed += 1
                progress.advance(task)
                self.memory_pool.maybe_gc()
                self.memory_pool.record_batch()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _process_single(self, record: LiteratureRecord, stats: PipelineStats) -> None:
        """Process a single record through the full pipeline.

        Flow: convert -> validate -> clean -> lang/ocr -> parse -> extract -> quality -> save
        """

        self._update_progress(stage="started", current_file=str(record.original_path))
        pdf_path = Path(record.original_path)
        ext = pdf_path.suffix.lower()
        start_time = time.monotonic()

        # Create conversion report
        report = self.report_manager.create_report(
            file_id=record.file_id,
            original_path=record.original_path,
            original_format=ext,
        )

        # Read DOCX directly when the configured local Office parser supports it.
        # Rendering a DOCX with the lightweight PDF converter loses CJK and tables.
        direct_docx = ext == ".docx" and self.config.mineru.preferred_backend_for_office == "markitdown"
        source_pdf = None
        if not direct_docx:
            if ext != ".pdf":
                report.record_stage_start("stage_1_format_conversion")
                self._update_progress(stage="format_conversion")
                pdf_path = self._stage_convert(record, pdf_path, report, stats)
                if pdf_path is None:
                    self._finalize_failed(
                        record, report, stats, "No usable conversion; manual PDF conversion required",
                        manual=True,
                    )
                    self._update_progress(failed_delta=1)
                    return
                report.record_stage_end("stage_1_format_conversion")

                report.record_stage_start("stage_2_quality_validation")
                if not self._stage_validate(pdf_path, report, stats):
                    self._finalize_failed(record, report, stats, "Quality validation failed", manual=True)
                    self._update_progress(failed_delta=1)
                    return
                report.record_stage_end("stage_2_quality_validation")

            # Cleaning can remove blank pages; keep evidence from the uncleaned PDF.
            source_pdf = pdf_path
            report.record_stage_start("stage_3_pdf_cleaning")
            cleaned_path = self._stage_clean(pdf_path, report, stats, output_id=record.file_id)
            if cleaned_path is not None:
                pdf_path = cleaned_path
            report.record_stage_end("stage_3_pdf_cleaning")

            report.record_stage_start("stage_4_lang_ocr")
            detection = self.language_detector.detect(pdf_path)
            if self.config.mineru.auto_detect_language:
                logger.info("Language detected: %s (confidence=%.2f, needs_ocr=%s)",
                            detection.language, detection.confidence, detection.needs_ocr)
                self.pdf_processor._converter.language = detection.language
            if self.config.mineru.auto_detect_ocr and detection.needs_ocr:
                logger.info("OCR requested for %s (chars_per_page=%.1f)",
                            pdf_path.name, detection.chars_per_page)
                self.pdf_processor._converter.enable_ocr = True
            report.record_stage_end("stage_4_lang_ocr")

        parse_stage = "stage_5_document_parse" if direct_docx else "stage_5_pdf_parse"
        report.record_stage_start(parse_stage)
        self._update_progress(stage="document_parsing" if direct_docx else "pdf_parsing")
        self.db.update_status(record.file_id, ProcessingStatus.PARSING)
        parse_result = self.pdf_processor.process(
            pdf_path, source_pdf=source_pdf, output_id=record.file_id,
        )
        if parse_result is None or (direct_docx and not parse_result.content.strip()):
            reason = "No readable DOCX content" if direct_docx else "PDF parsing failed"
            report.add_anomaly(AnomalyLevel.ERROR, "parsing", reason)
            self._finalize_failed(record, report, stats, reason)
            self._update_progress(failed_delta=1)
            return

        record.mineru_output_path = parse_result.raw_path
        self.db.upsert_record(record)
        report.record_stage_end(parse_stage)

        # --- Stage 5.5: Structured output (auto-enable for supported backends) ---
        if self.config.structured_output.enabled or self.config.mineru.backend in self.config.structured_output.auto_enable_backends:
            try:
                from smartlit.structured_output import StructuredDocument
                # Save structured output alongside the parse result
                output_dir = Path(parse_result.raw_path).parent if parse_result.raw_path else Path("parsed_output") / record.file_id
                output_dir.mkdir(parents=True, exist_ok=True)
                structure_path = output_dir / "structure.json"
                if not structure_path.exists():
                    structure_path.write_text(
                        '{"content_length": ' + str(len(parse_result.content)) + '}',
                        encoding="utf-8"
                    )
                    logger.info("Structured output saved: %s", structure_path)
            except Exception as e:
                logger.debug("Structured output skipped: %s", e)

        report.record_stage_start("stage_6_ai_extract")
        self._update_progress(stage="ai_extraction")
        # --- Stage 6: AI extract ---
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
            self._update_progress(failed_delta=1)
            return

        report.record_stage_end("stage_6_ai_extract")

        report.record_stage_start("stage_7_quality")
        # --- Stage 7: Quality assessment ---
        quality_report = self.quality_assessor.assess(knowledge)
        record.quality_score = quality_report.score
        record.quality_issues = quality_report.issues
        record.needs_review = quality_report.needs_review
        report.quality = quality_report.to_dict()
        report.record_stage_end("stage_7_quality")
        if quality_report.needs_review:
            logger.warning("Low quality score %d for %s, flagged for review", quality_report.score, record.original_path)

        report.record_stage_start("stage_8_classification")
        # --- Stage 8: Classification (Phase 3 T3.1) ---
        if self.config.classifier.enabled:
            try:
                classify_result = self.classifier.classify_with_tags(
                    title=knowledge.title,
                    authors=knowledge.authors,
                    year=knowledge.year,
                    abstract=knowledge.abstract_zh if hasattr(knowledge, 'abstract_zh') else None,
                    keywords=list(knowledge.keywords) if knowledge.keywords else None,
                )
                record.category = classify_result.category
                record.classification_confidence = classify_result.confidence
                record.classification_method = classify_result.method
                record.research_tags = classify_result.research_tags
                record.archive_folder = classify_result.archive_folder
                stats.classified += 1
                logger.info("Classified: category=%s, tags=%s, archive=%s",
                            record.category, record.research_tags, record.archive_folder)
            except Exception as e:
                logger.warning("Classification failed: %s", e)
                stats.classification_failed += 1
        report.record_stage_end("stage_8_classification")

        report.record_stage_start("stage_9_obsidian_save")
        self._update_progress(stage="obsidian_save")
        # --- Stage 9: Obsidian save ---
        self.db.update_status(record.file_id, ProcessingStatus.SAVING)
        note_path = self.obsidian_writer.write(
            knowledge, record.original_path, quality_score=record.quality_score,
            quality_issues=record.quality_issues, needs_review=record.needs_review,
            category=record.category, research_tags=record.research_tags,
            source_pdf=parse_result.source_pdf if isinstance(parse_result, ParseResult) else None,
            source_pages=(
                {page["page"]: page["text"] for page in parse_result.page_texts}
                if isinstance(parse_result, ParseResult) else None
            ),
        )
        record.obsidian_note_path = note_path
        record.title = knowledge.title
        record.authors = knowledge.authors
        record.year = knowledge.year
        record.doi = knowledge.doi
        self.db.upsert_record(record)
        self.db.update_status(record.file_id, ProcessingStatus.COMPLETED)
        record.status = ProcessingStatus.COMPLETED
        stats.processed += 1
        stats.notes_generated += 1
        self._update_progress(completed_delta=1)


        # --- Stage 10: Incremental vector indexing ---
        if self.config.vector_store.enabled and self.config.vector_store.auto_increment:
            try:
                self._update_progress(stage="vector_indexing")
                self.vector_store.index_record(record)
                report.record_stage_start("stage_10_vector_index")
                report.record_stage_end("stage_10_vector_index")
            except Exception:
                report.add_anomaly(
                    AnomalyLevel.WARNING, "vector_indexing",
                    "Note was saved but could not be indexed for search.",
                )
                logger.warning("Incremental vector indexing failed for %s", record.file_id, exc_info=True)

        # Finalize report
        duration_ms = int((time.monotonic() - start_time) * 1000)
        report.processing_duration_ms = duration_ms
        report.conversion_status = ConversionStatus.SUCCESS
        report.final_path = str(pdf_path)
        try:
            report.final_size_bytes = pdf_path.stat().st_size
        except Exception as exc:
            logger.warning("Pipeline step failed: %s", exc, exc_info=True)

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
        converted = self.format_converter.convert(
            pdf_path, allow_stub=False, output_id=record.file_id,
        )
        conv_duration = int((_time.monotonic() - conv_start) * 1000)

        report.conversion_duration_ms = conv_duration

        if converted is None:
            report.conversion_status = ConversionStatus.FAILED
            report.add_anomaly(
                AnomalyLevel.ERROR,
                "conversion",
                "All conversion tiers failed for %s" % pdf_path.suffix,
            )
            stats.needs_manual += 1
            return None

        report.conversion_status = ConversionStatus.DEGRADED
        report.converted_path = str(converted)
        try:
            report.converted_size_bytes = converted.stat().st_size
        except Exception as exc:
            logger.warning("Pipeline step failed: %s", exc, exc_info=True)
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
        *,
        output_id: str | None = None,
    ) -> Path | None:
        """Run PDF cleaning (password removal, rotation, cropping, blank page removal)."""
        if not self.config.cleaner.enabled:
            return None

        try:
            cleaned = self.pdf_cleaner.clean(pdf_path, output_id=output_id)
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
        *,
        manual: bool = False,
    ) -> None:
        """Record a failure without implying that every failed stage needs conversion."""
        self.db.update_status(record.file_id, ProcessingStatus.FAILED, reason)
        report.conversion_status = ConversionStatus.NEEDS_MANUAL if manual else ConversionStatus.FAILED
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
        """Run records in order: parser state and SQLite are shared inside the job."""
        for record in records:
            if not self.controller.begin_file(str(record.original_path)):
                logger.info("Stop signal received, halting pipeline")
                break
            processed_before, failed_before = stats.processed, stats.failed
            notes_before = stats.notes_generated
            try:
                self._process_single(record, stats)
            except Exception as exc:
                logger.exception("Unhandled error processing %s", record.original_path)
                self.db.update_status(record.file_id, ProcessingStatus.FAILED, str(exc))
                stats.failed += 1
                self._update_progress(failed_delta=1)
            finally:
                failure_count = stats.failed - failed_before
                stats.record_file_result(
                    record.original_path, "failed" if failure_count else "submitted",
                    processed=stats.processed - processed_before, failed=failure_count,
                    notes_generated=stats.notes_generated - notes_before,
                )
                self.controller.end_file()
