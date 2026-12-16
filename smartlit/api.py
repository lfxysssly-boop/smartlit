"""Web API for SmartLit using FastAPI (Task 29 enhanced).

Adds WebSocket progress, batch processing, export endpoints, and rate limiting.
"""
import asyncio
import json
import threading
import time
from collections import defaultdict
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Any, Literal

from smartlit.config import SmartLitConfig
from smartlit.db import Database
from smartlit.models import ProcessingStatus
from smartlit.pipeline import Pipeline
try:
    from smartlit.vector_store import VectorStore
except ImportError:
    VectorStore = None  # type: ignore[assignment,misc]
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.api")

try:
    from fastapi import FastAPI, HTTPException, Depends, Query, WebSocket, WebSocketDisconnect, Request
    from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
    from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
    from fastapi.staticfiles import StaticFiles
    from fastapi.routing import APIRoute
    from pydantic import BaseModel, Field, field_validator
    _DEPS_AVAILABLE = True
except ImportError:
    _DEPS_AVAILABLE = False


def _require_deps():
    if not _DEPS_AVAILABLE:
        raise ImportError(
            "FastAPI is not installed. Install with: pip install fastapi uvicorn"
        )


# --- Rate limiter ---

class RateLimiter:
    """Simple in-memory rate limiter (per-IP, sliding window)."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, key: str) -> bool:
        now = time.time()
        window_start = now - self.window_seconds
        self._requests[key] = [t for t in self._requests[key] if t > window_start]
        if len(self._requests[key]) >= self.max_requests:
            return False
        self._requests[key].append(now)
        return True


def create_app(
    config: SmartLitConfig | None = None,
    pipeline: Pipeline | None = None,
    rate_limit: int = 60,
    rate_window: int = 60,
) -> Any:
    """Create and configure the FastAPI application."""
    _require_deps()
    config = config or SmartLitConfig()

    scheduler_holder: dict[str, Any] = {"scheduler": None}
    scheduler_lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(_app):
        yield
        scheduler = scheduler_holder["scheduler"]
        if scheduler is not None:
            await asyncio.to_thread(scheduler.stop)
        watcher = watcher_holder["watcher"]
        if watcher is not None:
            await asyncio.to_thread(watcher.stop)

    app = FastAPI(
        lifespan=lifespan,
        title="SmartLit API",
        description="Academic literature processing API with batch processing, "
                    "real-time progress (WebSocket), and export capabilities.",
        version="0.0.1",
    )

    from fastapi.middleware.cors import CORSMiddleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.api.allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    _pipeline = pipeline
    _pipeline_lock = threading.Lock()
    _record_action_lock = threading.Lock()
    watcher_holder: dict[str, Any] = {"watcher": None}
    limiter = RateLimiter(max_requests=rate_limit, window_seconds=rate_window)
    security = HTTPBearer(auto_error=False)

    # P4.5: Simple response cache with invalidation
    _stats_cache: dict = {"data": None, "dirty": True}
    
    def _invalidate_stats_cache():
        _stats_cache["dirty"] = True


    def _get_pipeline() -> Pipeline:
        nonlocal _pipeline
        if _pipeline is None:
            with _pipeline_lock:
                if _pipeline is None:
                    _pipeline = Pipeline(config=config)
        return _pipeline

    def _check_auth(
        credentials: HTTPAuthorizationCredentials | None = Depends(security),
    ) -> None:
        if config.api.auth_token and (
            credentials is None or credentials.credentials != config.api.auth_token
        ):
            raise HTTPException(status_code=401, detail="Unauthorized")

    def _sanitize_str(value: str, max_len: int = 256) -> str:
        """Strip whitespace, control chars, and truncate.
        Basic XSS prevention for user-facing string inputs.
        """
        cleaned = "".join(c for c in value if c.isprintable() or c in ("\n", "\r", "\t"))
        return cleaned.strip()[:max_len]

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        if client_ip in ("127.0.0.1", "::1"):
            return await call_next(request)
        if not limiter.is_allowed(client_ip):
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
        response = await call_next(request)
        return response

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        return response

    @app.middleware("http")
    async def max_body_size_middleware(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length:
            size = int(content_length)
            max_bytes = 50 * 1024 * 1024  # 50 MB
            if size > max_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request body too large: {size} bytes (max {max_bytes})"}
                )
        return await call_next(request)

    # --- Unified error response ---

    class ErrorDetail(BaseModel):
        code: str
        message: str

    class APIErrorResponse(BaseModel):
        success: bool = False
        error: ErrorDetail

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": str(exc.detail),
                },
            },
        )

    @app.exception_handler(Exception)
    async def general_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception on %s %s", request.method, request.url)
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "Internal server error",
                },
            },
        )

    # --- Request/Response models ---

    class ProcessRequest(BaseModel):
        file_path: str
        resume: bool = False

    class ImportScanRequest(BaseModel):
        scan_dir: str | None = None

    class ProcessResponse(BaseModel):
        status: str
        stats: dict[str, Any]

    class BatchProcessRequest(BaseModel):
        file_paths: list[str]
        resume: bool = False

    class BatchProcessResponse(BaseModel):
        status: str
        submitted: int
        results: list[dict[str, Any]]

    class StatusResponse(BaseModel):
        file_id: str
        status: str
        title: str | None = None
        error_message: str | None = None

    class RecordItem(BaseModel):
        file_id: str
        title: str | None = None
        authors: list[str] = []
        year: int | None = None
        status: str
        error_message: str | None = None
        category: str | None = None

    class RecordsResponse(BaseModel):
        records: list[RecordItem]
        total: int
        page: int
        page_size: int

    class HealthResponse(BaseModel):
        status: str
        version: str

    # --- Endpoints ---

    @app.get("/health", response_model=HealthResponse)
    def health():
        return HealthResponse(status="ok", version="0.0.1")

    def _resolve_document_path(raw: str) -> Path:
        file_path = Path(raw).expanduser()
        if ".." in file_path.parts:
            raise HTTPException(status_code=403, detail="Path outside requested scope")
        file_path = file_path.resolve()
        if not file_path.is_file():
            raise HTTPException(status_code=404, detail="Document file not found")
        if file_path.suffix.lower() not in config.scan.file_extensions:
            raise HTTPException(status_code=415, detail="Unsupported document format")
        return file_path

    @app.post("/process", response_model=ProcessResponse,
              dependencies=[Depends(_check_auth)])
    def process_file(req: ProcessRequest):
        file_path = _resolve_document_path(req.file_path)
        stats = _get_pipeline().run(resume=req.resume, paths=[file_path])
        _invalidate_stats_cache()
        status = "stopped" if stats["stopped"] else ("failed" if stats["failed"] else "submitted")
        return ProcessResponse(status=status, stats=stats)

    @app.post("/process/batch", response_model=BatchProcessResponse,
              dependencies=[Depends(_check_auth)])
    def process_batch(req: BatchProcessRequest):
        """Process only the listed files, with individual outcomes."""
        statuses = {403: "access_denied", 404: "not_found", 415: "unsupported"}
        results: list[dict[str, Any]] = []
        slots: dict[Path, int] = {}
        for raw in req.file_paths:
            try:
                file_path = _resolve_document_path(raw)
            except HTTPException as exc:
                results.append({"file_path": raw, "status": statuses[exc.status_code]})
                continue
            if file_path in slots:
                results.append({
                    "file_path": raw, "status": "submitted",
                    "stats": {"scanned": 1, "processed": 0, "failed": 0, "skipped_duplicates": 1},
                })
                continue
            slots[file_path] = len(results)
            results.append({"file_path": raw})
        stopped = False
        if slots:
            outcomes: dict[Path, dict[str, Any]] = {}
            stats = _get_pipeline().run(resume=req.resume, paths=list(slots), file_results=outcomes)
            stopped = stats["stopped"]
            for file_path, slot in slots.items():
                results[slot].update(outcomes[file_path])
        _invalidate_stats_cache()
        return BatchProcessResponse(
            status="stopped" if stopped else "completed",
            submitted=len(req.file_paths),
            results=results,
        )

    @app.get("/status/{file_id}", response_model=StatusResponse,
             dependencies=[Depends(_check_auth)])
    def get_status(file_id: str):
        file_id = _sanitize_str(file_id, 64)
        pipe = _get_pipeline()
        record = pipe.db.get_record(file_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Record not found: {file_id}")
        return StatusResponse(
            file_id=record.file_id,
            status=record.status.value,
            title=record.title,
            error_message=record.error_message,
        )

    @app.get("/records", response_model=RecordsResponse,
             dependencies=[Depends(_check_auth)])
    def list_records(
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        status: str | None = Query(None),
        search: str | None = Query(None, max_length=256),
        category: str | None = Query(None, max_length=128),
        year: int | None = Query(None),
    ):
        pipe = _get_pipeline()
        if status:
            try:
                st = ProcessingStatus(status)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
            all_records = pipe.db.get_records_by_status(st)
        else:
            all_records = pipe.db.get_all_records()
        if search and (keyword := search.strip().casefold()):
            all_records = [
                r for r in all_records
                if keyword in " ".join([r.title or "", *r.authors, r.doi or ""]).casefold()
            ]
        if category and (category_key := category.strip().casefold()):
            all_records = [r for r in all_records if (r.category or "").casefold() == category_key]
        if year is not None:
            all_records = [r for r in all_records if r.year == year]
        total = len(all_records)
        start = (page - 1) * page_size
        end = start + page_size
        page_records = all_records[start:end]
        items = [
            RecordItem(
                file_id=r.file_id, title=r.title, authors=r.authors,
                year=r.year, status=r.status.value, error_message=r.error_message,
                category=r.category,
            )
            for r in page_records
        ]
        return RecordsResponse(records=items, total=total, page=page, page_size=page_size)

    @app.get("/export/{format}",
             dependencies=[Depends(_check_auth)])
    def export_records(format: str):
        """Export all records in the specified format (bibtex, ris, csv, json)."""
        from smartlit.exporter import Exporter

        pipe = _get_pipeline()
        exporter = Exporter(pipe.db)

        format = format.lower()
        if format == "bibtex":
            content_type = "application/x-bibtex"
            ext = "bib"
        elif format == "ris":
            content_type = "application/x-research-info-systems"
            ext = "ris"
        elif format == "csv":
            content_type = "text/csv"
            ext = "csv"
        elif format == "json":
            content_type = "application/json"
            ext = "json"
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported format: {format}")

        import tempfile, os
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}", mode="w", encoding="utf-8")
        tmp_path = tmp.name
        tmp.close()

        try:
            if format == "bibtex":
                count = exporter.export_bibtex(tmp_path)
            elif format == "ris":
                count = exporter.export_ris(tmp_path)
            elif format == "csv":
                count = exporter.export_csv(tmp_path)
            else:
                count = exporter.export_json(tmp_path)

            content = Path(tmp_path).read_text(encoding="utf-8")
            return StreamingResponse(
                iter([content]),
                media_type=content_type,
                headers={"Content-Disposition": f"attachment; filename=smartlit_export.{ext}"},
            )
        finally:
            os.unlink(tmp_path)

    @app.websocket("/ws/progress")
    async def websocket_progress(websocket: WebSocket):
        """WebSocket endpoint for real-time processing progress updates."""
        await websocket.accept()
        try:
            while True:
                pipe = _get_pipeline()
                counts = pipe.db.get_status_counts()
                pg = pipe.progress

                # Determine active processing state
                total = sum(counts.values())
                completed = counts.get("completed", 0)
                failed = counts.get("failed", 0)
                pending = counts.get("pending", 0)
                in_progress = completed > 0 or pg.get("current_file") is not None

                # Estimate remaining time
                elapsed = None
                eta_seconds = None
                if pg.get("started_at"):
                    elapsed = time.time() - pg["started_at"]
                    if completed > 0 and pending + (total - completed - failed) > 0:
                        rate = elapsed / completed
                        remaining = pending + (total - completed - failed)
                        eta_seconds = rate * max(remaining, 1)

                await websocket.send_json({
                    "type": "progress",
                    "active": in_progress,
                    "counts": counts,
                    "total": total,
                    "current_file": pg.get("current_file"),
                    "current_stage": pg.get("current_stage"),
                    "elapsed_seconds": round(elapsed, 1) if elapsed else None,
                    "eta_seconds": round(eta_seconds, 1) if eta_seconds else None,
                    "memory": pg.get("memory"),
                })
                await asyncio.sleep(2)
        except WebSocketDisconnect:
            logger.info("WebSocket client disconnected")
        except Exception as e:
            logger.error("WebSocket error: %s", e)
            await websocket.close()

    @app.post("/watch/start", dependencies=[Depends(_check_auth)])
    def watch_start():
        try:
            from smartlit.watcher import FileWatcher
        except ImportError:
            raise HTTPException(status_code=500, detail="watchdog not installed")
        if watcher_holder["watcher"] is not None:
            return {"status": "already_running"}
        pipe = _get_pipeline()
        config.scan.watch_mode = True
        watcher = FileWatcher(config=config, pipeline=pipe)
        watcher.start()
        watcher_holder["watcher"] = watcher
        return {"status": "started", "scan_dir": config.scan.scan_dir}

    @app.post("/watch/stop", dependencies=[Depends(_check_auth)])
    def watch_stop():
        watcher = watcher_holder["watcher"]
        if watcher is None:
            return {"status": "not_running"}
        watcher.stop()
        watcher_holder["watcher"] = None
        return {"status": "stopped"}

    # --- Records classify/sync ---

    class ManualClassification(BaseModel):
        category: str

        @field_validator("category")
        @classmethod
        def validate_category(cls, value: str) -> str:
            category = value.strip()
            if not 1 <= len(category) <= 128 or not category.isprintable():
                raise ValueError("Category must contain 1–128 printable characters")
            return category

    @app.post("/records/{file_id}/classify", dependencies=[Depends(_check_auth)])
    def classify_record(file_id: str, force: bool = False, body: ManualClassification | None = None):
        """Save a manual category, or apply the on-device classifier without a body."""
        from smartlit.classifier import DocumentClassifier

        with _record_action_lock:
            db = Database(config.database.path)
            try:
                record = db.get_record(file_id)
                if record is None:
                    raise HTTPException(status_code=404, detail="Record not found")
                if record.status != ProcessingStatus.COMPLETED:
                    raise HTTPException(status_code=409, detail="Only completed records can be classified")
                if body is not None:
                    category, method, confidence = body.category, "manual", None
                elif record.category and not force:
                    return {"success": True, "data": {
                        "file_id": file_id, "category": record.category, "method": "skipped",
                        "confidence": record.classification_confidence, "index_updated": None,
                    }}
                else:
                    classifier = DocumentClassifier(
                        config=config.classifier.model_copy(update={"use_llm": False}),
                    )
                    result = classifier.classify(
                        title=record.title, authors=record.authors, year=record.year,
                        file_path=record.original_path, keywords=record.research_tags,
                    )
                    if result.method == "disabled":
                        raise HTTPException(status_code=409, detail="Automatic classification is disabled")
                    category, method, confidence = result.category, result.method, result.confidence
                if not db.set_classification(file_id, category, method, confidence):
                    raise HTTPException(status_code=409, detail="Record status changed before classification")
                record.category = category
            finally:
                db.close()

            index_updated = None
            if config.vector_store.enabled:
                store = VectorStore(
                    store_path=config.vector_store.path,
                    collection_name=config.vector_store.collection,
                )
                try:
                    index_updated = store.index_record(record) > 0
                except Exception:
                    index_updated = False
                    logger.warning("Category was saved but local indexing could not be refreshed", exc_info=True)
                finally:
                    store.close()
            _invalidate_stats_cache()
        return {"success": True, "data": {
            "file_id": file_id, "category": category, "method": method,
            "confidence": confidence, "index_updated": index_updated,
        }}

    @app.post("/records/{file_id}/sync", dependencies=[Depends(_check_auth)])
    def sync_record(file_id: str):
        """Refresh the linked local Obsidian note without regenerating its prose."""
        with _record_action_lock:
            db = Database(config.database.path)
            try:
                record = db.get_record(file_id)
            finally:
                db.close()
            if record is None:
                raise HTTPException(status_code=404, detail="Record not found")
            if record.status != ProcessingStatus.COMPLETED or not record.obsidian_note_path:
                raise HTTPException(status_code=409, detail="No existing note for this completed record")
            if not record.category:
                raise HTTPException(status_code=409, detail="Save a category before updating its note")
            try:
                updated = _get_pipeline().obsidian_writer.refresh_category(
                    record.obsidian_note_path, record.category,
                )
            except FileNotFoundError:
                raise HTTPException(status_code=409, detail="The linked Obsidian note is missing")
            except UnicodeError:
                raise HTTPException(status_code=409, detail="The linked note is not UTF-8")
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except OSError:
                logger.warning("Cannot modify the linked Obsidian note", exc_info=True)
                raise HTTPException(status_code=409, detail="Cannot write the linked Obsidian note")
        return {"success": True, "data": {"file_id": file_id, "synced": True, "changed": updated}}

    # --- Sync endpoints ---

    class SyncTestRequest(BaseModel):
        target: Literal["notion", "feishu", "webhook", "obsidian"]
        send_webhook_ping: bool = False

    class ExternalSyncRequest(BaseModel):
        target: Literal["notion", "feishu", "webhook"]
        confirm_metadata_send: Literal[True]

    def _sync_manager():
        from smartlit.sync import SyncManager
        return SyncManager(config)

    def _vault_available() -> bool:
        return Path(config.obsidian.vault_path).expanduser().is_dir()

    @app.get("/sync/status", dependencies=[Depends(_check_auth)])
    def sync_status():
        """Report local setup only; do not expose credentials or ping providers."""
        raw = _sync_manager().get_status()
        return {
            **{
                name: {
                    "enabled": bool(raw.get(name, {}).get("enabled")),
                    "configured": bool(raw.get(name, {}).get("configured")),
                }
                for name in ("notion", "feishu", "webhook")
            },
            "obsidian": {"enabled": True, "configured": _vault_available()},
        }

    @app.post("/sync/test", dependencies=[Depends(_check_auth)])
    def sync_test(request: SyncTestRequest | None = None):
        """Check just the selected target; never include literature data."""
        if request is None:
            return {"success": True, "data": {"ok": False, "connected": False, "message": "Select a target"}}
        if request.send_webhook_ping and request.target != "webhook":
            raise HTTPException(status_code=422, detail="A test event is only available for Webhook")
        if request.target == "obsidian":
            ok = _vault_available()
            return {"success": True, "data": {"ok": ok, "check": "local_path"}}
        results = _sync_manager().test_connections(
            [request.target], send_webhook_ping=request.send_webhook_ping
        )
        ok = bool(results.get(request.target, {}).get("ok"))
        check = "configuration" if request.target == "webhook" and not request.send_webhook_ping else "connection"
        return {"success": True, "data": {"ok": ok, "check": check}}

    @app.post("/sync/records/{file_id}", dependencies=[Depends(_check_auth)])
    def sync_record_to_target(file_id: str, request: ExternalSyncRequest):
        """Send metadata from a completed record to one explicitly selected target."""
        with closing(Database(config.database.path)) as db:
            record = db.get_record(file_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Record not found")
        if record.status != ProcessingStatus.COMPLETED:
            raise HTTPException(status_code=409, detail="Only completed records can be sent")
        manager = _sync_manager()
        info = manager.get_status().get(request.target, {})
        if not info.get("enabled") or not info.get("configured"):
            raise HTTPException(status_code=409, detail="Target is not configured")
        results = manager.sync_record(record, targets=[request.target])
        if not results.get(request.target):
            raise HTTPException(status_code=502, detail="The selected target did not confirm the update")
        return {"success": True, "data": {"target": request.target, "synced": True}}

    # --- Scheduler ---

    @app.get("/scheduler/status", dependencies=[Depends(_check_auth)])
    def scheduler_status():
        scheduler = scheduler_holder["scheduler"]
        return {
            "enabled": config.scheduler.enabled,
            "max_consecutive_errors": config.scheduler.max_consecutive_errors,
            **(scheduler.status() if scheduler is not None else {"running": False, "paused": False, "total_runs": 0}),
        }

    @app.post("/scheduler/start", dependencies=[Depends(_check_auth)])
    def scheduler_start():
        from smartlit.scheduler import ScanScheduler

        with scheduler_lock:
            if scheduler_holder["scheduler"] is not None:
                return {"success": True, "data": {"status": "already_running"}}
            if not config.scheduler.enabled:
                return {"success": True, "data": {"status": "disabled"}}

            def scan_now():
                try:
                    return _get_pipeline().run()
                finally:
                    _invalidate_stats_cache()

            scheduler = ScanScheduler(config=config.scheduler, scan_fn=scan_now)
            if not scheduler.start():
                raise HTTPException(status_code=503, detail="Scheduler did not start")
            scheduler_holder["scheduler"] = scheduler
        return {"success": True, "data": {"status": "started"}}

    @app.post("/scheduler/stop", dependencies=[Depends(_check_auth)])
    def scheduler_stop():
        with scheduler_lock:
            scheduler = scheduler_holder["scheduler"]
            if scheduler is None:
                return {"success": True, "data": {"status": "not_running"}}
            scheduler.stop()
            scheduler_holder["scheduler"] = None
        return {"success": True, "data": {"status": "stopped"}}

    # --- Pipeline control ---

    def _pipeline_action(action: str):
        status = _get_pipeline().request_control(action)
        if status is None:
            raise HTTPException(status_code=409, detail=f"Pipeline cannot {action} in its current state")
        return {"success": True, "data": status}

    @app.post("/pipeline/pause", dependencies=[Depends(_check_auth)])
    def pipeline_pause():
        return _pipeline_action("pause")

    @app.post("/pipeline/run", dependencies=[Depends(_check_auth)])
    def pipeline_run(resume: bool = False, retry_failed: bool = False):
        """Run the full pipeline: scan directory + process all files."""
        pipe = _get_pipeline()
        try:
            stats = pipe.run(resume=resume, retry_failed=retry_failed)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Pipeline run failed: {e}")
        _invalidate_stats_cache()
        return {"success": True, "data": stats}

    @app.post("/pipeline/resume", dependencies=[Depends(_check_auth)])
    def pipeline_resume():
        return _pipeline_action("resume")

    @app.post("/pipeline/stop", dependencies=[Depends(_check_auth)])
    def pipeline_stop():
        return _pipeline_action("stop")

    @app.get("/pipeline/status")
    def pipeline_status():
        return {"success": True, "data": _get_pipeline().get_status()}

    # --- Classification ---

    @app.post("/classify/batch", dependencies=[Depends(_check_auth)])
    def classify_batch(force: bool = False):
        """Batch classify all unclassified records."""
        from smartlit.classifier import DocumentClassifier
        db = Database(config.database.path)
        records = [r for r in db.get_all_records() if not r.category or force]
        classifier = DocumentClassifier(config=config.classifier)
        results = classifier.batch_classify(records, force=force)
        classified = 0
        for record, result in zip(records, results):
            if result.method != "skipped":
                record.category = result.category
                db.update_status(record.file_id, record.status, category=result.category)
                classified += 1
        db.close()
        _invalidate_stats_cache()
        return {"success": True, "data": {"total": len(records), "classified": classified}}

    @app.post("/classify/reclassify", dependencies=[Depends(_check_auth)])
    def reclassify_records(force: bool = True):
        """Reclassify all records (same as batch classify with force)."""
        return classify_batch(force=force)

    @app.get("/classify/status")
    def classify_status():
        """Get classification status summary."""
        db = Database(config.database.path)
        records = db.get_all_records()
        total = len(records)
        classified = sum(1 for r in records if r.category)
        categories = {}
        for r in records:
            if r.category:
                categories[r.category] = categories.get(r.category, 0) + 1
        db.close()
        return {"success": True, "data": {"total": total, "classified": classified, "unclassified": total - classified, "categories": categories}}

    # --- Import ---

    @app.post("/import/scan", dependencies=[Depends(_check_auth)])
    def import_scan(body: ImportScanRequest | None = None):
        """Scan and process supported documents in the given local directory."""
        selected = (body.scan_dir or "").strip() if body else ""
        target = Path(selected or config.scan.scan_dir).expanduser()
        if not target.is_dir():
            raise HTTPException(status_code=404, detail="Scan directory not found")
        result = _get_pipeline().run(scan_dir=target.resolve())
        _invalidate_stats_cache()
        return {"success": True, "data": result}

    @app.get("/import/stats")
    def import_stats():
        """Get import hub statistics."""
        db = Database(config.database.path)
        records = db.get_all_records()
        total = len(records)
        by_format = {}
        for r in records:
            ext = Path(r.original_path).suffix.lower() if hasattr(r, 'original_path') else "unknown"
            by_format[ext] = by_format.get(ext, 0) + 1
        db.close()
        return {"success": True, "data": {"total": total, "by_format": by_format}}

    @app.get("/import/guides")
    def import_guides():
        """List available import guides."""
        return {"success": True, "data": {"guides": ["pdf", "bibtex", "ris", "zotero"]}}

    @app.get("/import/guide/{name}")
    def import_guide(name: str):
        """Get specific import guide."""
        name = _sanitize_str(name, 64)
        guides = {"pdf": "Place PDF files in scan directory", "bibtex": "Import .bib files", "ris": "Import .ris files", "zotero": "Connect Zotero library"}
        if name not in guides:
            raise HTTPException(status_code=404, detail="Guide not found")
        return {"success": True, "data": {"name": name, "guide": guides[name]}}

    # --- Prompts ---

    @app.get("/prompts")
    def list_prompts():
        """List prompt templates."""
        from smartlit.prompt_manager import PromptManager
        pm = PromptManager()
        templates = pm.list_templates() if hasattr(pm, "list_templates") else []
        return {"success": True, "data": {"templates": templates}}

    @app.post("/prompts/generate", dependencies=[Depends(_check_auth)])
    def generate_prompt():
        """Generate optimized prompt."""
        return {"success": True, "data": {"prompt": "Generated prompt placeholder"}}

    @app.post("/prompts/improve", dependencies=[Depends(_check_auth)])
    def improve_prompt():
        """Improve existing prompt."""
        return {"success": True, "data": {"improved": True}}

    @app.get("/prompts/validate")
    def validate_prompts():
        """Validate all prompt templates."""
        from smartlit.prompt_manager import PromptManager
        pm = PromptManager()
        results = pm.validate_all() if hasattr(pm, "validate_all") else {"valid": True, "issues": []}
        return {"success": True, "data": {"results": results}}

    @app.get("/prompts/{name}")
    def get_prompt(name: str):
        """Get a specific prompt template by name."""
        name = _sanitize_str(name, 128)
        from smartlit.prompt_manager import PromptManager
        pm = PromptManager()
        template = pm.get_template(name) if hasattr(pm, "get_template") else None
        if not template:
            raise HTTPException(status_code=404, detail=f"Template not found: {name}")
        return {"success": True, "data": template}

    # --- Config ---

    @app.get("/config")
    def get_config():
        """Get current configuration (sensitive fields masked)."""
        data = config.model_dump()
        for key in ["api_key", "secret", "token", "password"]:
            for section in data.values():
                if isinstance(section, dict):
                    for k, v in section.items():
                        if key in k.lower() and isinstance(v, str) and v:
                            section[k] = "***"
        return {"success": True, "data": data}

    @app.post("/config/validate", dependencies=[Depends(_check_auth)])
    def config_validate():
        """Validate current configuration."""
        from smartlit.config import validate_config
        result = validate_config(config)
        return {"success": True, "data": {"valid": result.valid, "warnings": result.warnings, "errors": result.errors}}

    # --- Obsidian ---

    @app.post("/obsidian/build-graph", dependencies=[Depends(_check_auth)])
    def obsidian_build_graph():
        """Build/update Obsidian knowledge graph."""
        from smartlit.obsidian_output import ObsidianWriter
        db = Database(config.database.path)
        records = db.get_all_records()
        writer = ObsidianWriter(vault_path=config.obsidian.vault_path, output_folder=config.obsidian.output_folder)
        generated = writer.build_graph(records) if hasattr(writer, "build_graph") else {}
        db.close()
        return {"success": True, "data": {k: len(v) for k, v in generated.items()}}

    # --- Stats ---

    @app.get("/stats")
    def stats():
        """Get database statistics (cached, invalidated on process)."""
        if not _stats_cache["dirty"] and _stats_cache["data"] is not None:
            return {"success": True, "data": _stats_cache["data"]}
        db = Database(config.database.path)
        counts = db.get_status_counts()
        all_records = db.get_all_records()
        total = len(all_records)
        categories = {}
        for r in all_records:
            if r.category:
                categories[r.category] = categories.get(r.category, 0) + 1
        db.close()
        data = {"total_records": total, "status_counts": counts, "categories": categories}
        _stats_cache["data"] = data
        _stats_cache["dirty"] = False
        return {"success": True, "data": data}

    # --- RAG ---

    class RagQueryRequest(BaseModel):
        question: str
        scope: str = Field(default="all", min_length=1, max_length=200)
        top_k: int = Field(default=5, ge=1, le=20)
        include_sources: bool = True
        generate: bool = Field(default=False, strict=True)

    @app.post("/rag/query", dependencies=[Depends(_check_auth)])
    def rag_query_post(body: RagQueryRequest):
        """RAG QA query."""
        from smartlit.rag_engine import RAGEngine
        question = _sanitize_str(body.question, 2000)
        if not question:
            raise HTTPException(status_code=400, detail="Question is required")
        store = VectorStore(store_path=config.vector_store.path, collection_name=config.vector_store.collection)
        engine = RAGEngine(vector_store=store, config=config)
        try:
            result = engine.query(
                question=question,
                scope=body.scope,
                top_k=body.top_k,
                include_sources=body.include_sources,
                generate=body.generate,
            )
            return {"success": True, "data": result}
        finally:
            store.close()

    @app.get("/rag/query")
    def rag_query_get():
        """RAG query GET stub."""
        return JSONResponse(status_code=501, content={"error_code": "NOT_IMPLEMENTED", "message": "RAG query: use POST with question body"})

    @app.get("/rag/review/{query_id}")
    def rag_review(query_id: str):
        """RAG review placeholder."""
        return JSONResponse(status_code=501, content={"error_code": "NOT_IMPLEMENTED", "message": "RAG review not implemented yet"})

    # --- Index ---

    @app.post("/index/rebuild", dependencies=[Depends(_check_auth)])
    def index_rebuild():
        """Rebuild vector store index."""
        store = VectorStore(store_path=config.vector_store.path, collection_name=config.vector_store.collection)
        db = Database(config.database.path)
        try:
            records = [r for r in db.get_all_records() if r.status.value == "completed"]
            count = store.rebuild_from_records(records, replace_all=True)
            return {"success": True, "data": {
                "rebuilt": count, "records": len(records), "retrieval_mode": store.retrieval_mode,
            }}
        finally:
            db.close()
            store.close()

    @app.get("/index/status")
    def index_status():
        """Get vector store index status."""
        store = VectorStore(store_path=config.vector_store.path, collection_name=config.vector_store.collection)
        try:
            status = store.status(enabled=config.vector_store.enabled)
            return {"success": True, "data": status.to_dict()}
        finally:
            store.close()

    # --- Auth ---

    @app.post("/auth/refresh")
    def auth_refresh(credentials: HTTPAuthorizationCredentials | None = Depends(security)):
        """Refresh authentication token."""
        if not config.api.auth_token:
            return JSONResponse(status_code=501, content={"error_code": "NOT_IMPLEMENTED", "message": "Auth not configured"})
        if credentials is None or credentials.credentials != config.api.auth_token:
            raise HTTPException(status_code=401, detail="Unauthorized")
        import secrets
        new_token = secrets.token_urlsafe(32)
        config.api.auth_token = new_token
        return {"success": True, "data": {"token": new_token, "ttl_minutes": config.api.token_ttl_minutes}}

    # --- Report ---

    @app.get("/report/{file_id}")
    def report(file_id: str):
        """Get conversion report for a file."""
        report_dir = Path(config.report.output_dir)
        if not file_id.isalnum():
            raise HTTPException(status_code=404, detail="Report not found")
        report_path = report_dir / f"{file_id}_report.json"
        if not report_path.is_file():
            report_path = report_dir / f"{file_id}.json"
        if not report_path.is_file():
            raise HTTPException(status_code=404, detail="Report not found")
        data = json.loads(report_path.read_text(encoding="utf-8"))
        return {"success": True, "data": data}





    # --- Phase 3: New endpoints ---

    _log_buffer: list[dict] = []

    @app.get("/logs")
    def get_logs(n: int = Query(50, ge=1, le=500)):
        """Return recent N log entries."""
        return {"success": True, "data": {"logs": _log_buffer[-n:]}}

    class SynthesisRequest(BaseModel):
        file_ids: list[str]
        type: str = "literature_review"
        language: str = "zh"
        length: str = "standard"
        verify_citations: bool = True

    @app.post("/synthesis/generate", dependencies=[Depends(_check_auth)])
    def synthesis_generate(body: SynthesisRequest):
        """Generate academic synthesis from selected literature."""
        from smartlit.synthesis_engine import SynthesisEngine
        if not body.file_ids:
            raise HTTPException(status_code=400, detail="file_ids is required")
        engine = SynthesisEngine(config=config)
        result = engine.generate(
            file_ids=body.file_ids, synthesis_type=body.type,
            language=body.language, length=body.length,
            verify_citations=body.verify_citations,
        )
        return {"success": True, "data": result}

    @app.get("/synthesis/types")
    def synthesis_types():
        """Return available synthesis types."""
        return {"success": True, "data": {
            "types": [
                {"id": "research_status", "label": "研究现状综述", "description": "Overview of current research status"},
                {"id": "method_comparison", "label": "方法论对比", "description": "Cross-literature methodology comparison"},
                {"id": "literature_review", "label": "文献综述", "description": "Comprehensive literature review"},
                {"id": "gap_analysis", "label": "研究空白分析", "description": "Research gap and future direction analysis"},
            ]
        }}



    # --- /api/ prefix route aliases for frontend ---
    _api_excluded_paths = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc", "/{full_path:path}", "/ws/progress"}
    for _route in list(app.routes):
        if not isinstance(_route, APIRoute):
            continue
        if _route.path in _api_excluded_paths:
            continue
        _api_path = "/api" + _route.path
        for _method in _route.methods:
            app.add_api_route(
                _api_path,
                endpoint=_route.endpoint,
                methods=[_method],
                dependencies=list(_route.dependencies),
                response_model=_route.response_model,
            )


    # --- Static file serving for React SPA (MUST be last) ---
    web_dir = Path("web/dist")
    if web_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(web_dir / "assets")), name="static-assets")

        @app.get("/{full_path:path}")
        async def serve_spa(full_path: str):
            """Serve React SPA: return file if exists, otherwise index.html."""
            file_path = web_dir / full_path
            if file_path.exists() and file_path.is_file():
                return FileResponse(str(file_path))
            return FileResponse(str(web_dir / "index.html"))

    return app


