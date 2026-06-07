"""Logging utilities for SmartLit (Task 27 enhanced).

Supports structured JSON logging, rich terminal output, and per-module log levels.
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime
from typing import Any

try:
    from rich.logging import RichHandler
    _HAS_RICH = True
except ImportError:
    _HAS_RICH = False


class StructuredFormatter(logging.Formatter):
    """Format log records as structured JSON lines."""

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info and record.exc_info[1]:
            data["exception"] = {
                "type": type(record.exc_info[1]).__name__,
                "message": str(record.exc_info[1]),
            }
        # Include extra fields
        for key in ("file_id", "module", "error_code", "context"):
            val = getattr(record, key, None)
            if val is not None:
                data[key] = val
        return json.dumps(data, ensure_ascii=False)


# --- Per-module log levels ---
_MODULE_LEVELS: dict[str, int] = {}


def set_module_level(module_name: str, level: str | int) -> None:
    """Set the log level for a specific module logger."""
    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.INFO)
    _MODULE_LEVELS[module_name] = level
    logger = logging.getLogger(module_name)
    logger.setLevel(level)


def setup_logger(
    name: str = "smartlit",
    level: str = "INFO",
    log_file: str | None = None,
    structured: bool = False,
) -> logging.Logger:
    """Configure logging with Rich terminal output + optional file + optional JSON.

    Parameters
    ----------
    name:
        Logger name.
    level:
        Default log level.
    log_file:
        Optional file path for log output.
    structured:
        If True, use JSON formatter for file output.
    """
    logger = logging.getLogger(name)
    effective_level = _MODULE_LEVELS.get(name, getattr(logging, level.upper(), logging.INFO))
    logger.setLevel(effective_level)

    # Prevent duplicate handlers on repeated calls
    if logger.handlers:
        return logger

    # Rich terminal handler
    if _HAS_RICH:
        rich_handler = RichHandler(
            show_time=True, show_path=False, markup=True, rich_tracebacks=True
        )
        rich_handler.setLevel(logging.DEBUG)
        logger.addHandler(rich_handler)
    else:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
        )
        stream_handler.setLevel(logging.DEBUG)
        logger.addHandler(stream_handler)

    # Optional file handler
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        if structured:
            file_handler.setFormatter(StructuredFormatter())
        else:
            file_handler.setFormatter(
                logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
            )
        file_handler.setLevel(logging.DEBUG)
        logger.addHandler(file_handler)

    return logger
