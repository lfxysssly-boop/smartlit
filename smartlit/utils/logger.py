import logging
import sys
from rich.logging import RichHandler


def setup_logger(name: str = "smartlit", level: str = "INFO", log_file: str | None = None) -> logging.Logger:
    """Configure structured logging with Rich terminal output + optional file output."""
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    rich_handler = RichHandler(show_time=True, show_path=False, markup=True, rich_tracebacks=True)
    rich_handler.setLevel(logging.DEBUG)
    logger.addHandler(rich_handler)

    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"))
        file_handler.setLevel(logging.DEBUG)
        logger.addHandler(file_handler)

    return logger
