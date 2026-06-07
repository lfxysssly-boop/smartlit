"""Web API for SmartLit using FastAPI (Task 29 enhanced).

Adds WebSocket progress, batch processing, export endpoints, and rate limiting.
"""
import asyncio
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from smartlit.config import SmartLitConfig
from smartlit.db import Database
from smartlit.models import ProcessingStatus
from smartlit.pipeline import Pipeline
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.api")

try:
    from fastapi import FastAPI, HTTPException, Depends, Query, WebSocket, WebSocketDisconnect, Request
    from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
    from fastapi.responses import JSONResponse, StreamingResponse
    from pydantic import BaseModel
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

    app = FastAPI(
        title="SmartLit API",
        description="Academic literature processing API with batch processing, "
                    "real-time progress (WebSocket), and export capabilities.",
        version="0.2.0",
    )

    _pipeline = pipeline
    watcher_holder: dict[str, Any] = {"watcher": None}
    limiter = RateLimiter(max_requests=rate_limit, window_seconds=rate_window)
    security = HTTPBearer(auto_error=False)

    def _get_pipeline() -> Pipeline:
        nonlocal _pipeline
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

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        if not limiter.is_allowed(client_ip):
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
        response = await call_next(request)
        return response

    # --- Request/Response models ---

    class ProcessRequest(BaseModel):
        file_path: str
        resume: bool = False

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
        return HealthResponse(status="ok", version="0.2.0")

    @app.post("/process", response_model=ProcessResponse,
              dependencies=[Depends(_check_auth)])
    def process_file(req: ProcessRequest):
        file_path = Path(req.file_path)
        if not file_path.exists():
            raise HTTPException(status_code=404, detail=f"File not found: {req.file_path}")
        pipe = _get_pipeline()
        original_scan_dir = pipe.scan_dir
        pipe.scan_dir = str(file_path.parent)
        try:
            stats = pipe.run(resume=req.resume)
        finally:
            pipe.scan_dir = original_scan_dir
        return ProcessResponse(status="submitted", stats=stats)

    @app.post("/process/batch", response_model=BatchProcessResponse,
              dependencies=[Depends(_check_auth)])
    def process_batch(req: BatchProcessRequest):
        """Submit multiple files for batch processing."""
        pipe = _get_pipeline()
        results = []
        for fp in req.file_paths:
            file_path = Path(fp)
            if not file_path.exists():
                results.append({"file_path": fp, "status": "not_found"})
                continue
            original_scan_dir = pipe.scan_dir
            pipe.scan_dir = str(file_path.parent)
            try:
                stats = pipe.run(resume=req.resume)
                results.append({"file_path": fp, "status": "submitted", "stats": stats})
            except Exception as e:
                results.append({"file_path": fp, "status": "error", "error": str(e)})
            finally:
                pipe.scan_dir = original_scan_dir
        return BatchProcessResponse(
            status="completed",
            submitted=len(req.file_paths),
            results=results,
        )

    @app.get("/status/{file_id}", response_model=StatusResponse,
             dependencies=[Depends(_check_auth)])
    def get_status(file_id: str):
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
        total = len(all_records)
        start = (page - 1) * page_size
        end = start + page_size
        page_records = all_records[start:end]
        items = [
            RecordItem(
                file_id=r.file_id, title=r.title, authors=r.authors,
                year=r.year, status=r.status.value, error_message=r.error_message,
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
                await websocket.send_json({
                    "type": "progress",
                    "counts": counts,
                    "total": sum(counts.values()),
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

    return app
