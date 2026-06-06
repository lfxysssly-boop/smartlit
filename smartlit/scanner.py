from __future__ import annotations
import fnmatch
from pathlib import Path
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.scanner")


class DocumentScanner:
    """Recursively scan directories for target document files."""

    def __init__(self, extensions: list[str] | None = None, ignore_patterns: list[str] | None = None):
        self.extensions = extensions or [".pdf"]
        self.ignore_patterns = ignore_patterns or ["*.tmp", ".*", "~*"]

    def scan(self, directory: str | Path) -> list[Path]:
        """Recursively scan directory, return matching file paths."""
        directory = Path(directory).resolve()
        if not directory.is_dir():
            logger.warning(f"Scan target does not exist or is not a directory: {directory}")
            return []

        results: list[Path] = []
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            if self._should_ignore(path):
                continue
            if path.suffix.lower() in self.extensions:
                results.append(path)

        logger.info(f"Scan complete: {directory} -> {len(results)} files found")
        return results

    def _should_ignore(self, path: Path) -> bool:
        name = path.name
        for pattern in self.ignore_patterns:
            if fnmatch.fnmatch(name, pattern):
                return True
        return False
