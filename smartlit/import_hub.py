"""Unified import hub for SmartLit (Phase 2.2 T2.7).

Centralizes all import operations: scan import directory, detect format,
delegate to appropriate importer, and track statistics.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from smartlit.config import ImportHubConfig
from smartlit.importers import (
    IMPORTERS,
    ImportedRecord,
    get_importer,
    import_file,
)
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.import_hub")

# Guide messages for formats that need manual export
IMPORT_GUIDES: dict[str, dict[str, str]] = {
    "mendeley": {
        "name": "Mendeley",
        "steps": (
            "1. Open Mendeley Reference Manager\n"
            "2. Select the references you want to export\n"
            "3. File -> Export -> RIS or BibTeX format\n"
            "4. Place the exported file(s) in the import directory"
        ),
        "note": "Mendeley v2+ has no local SQLite database. Use the built-in export feature.",
    },
    "endnote": {
        "name": "EndNote",
        "steps": (
            "1. Open your EndNote library\n"
            "2. Select references -> File -> Export\n"
            "3. Choose XML, RIS, or BibTeX format\n"
            "4. Place the exported file(s) in the import directory"
        ),
        "note": ".enl files cannot be read directly. Export to RIS/BibTeX/XML first.",
    },
    "wanfang": {
        "name": "Wanfang (Wanfang Data)",
        "steps": (
            "1. Log in to https://www.wanfangdata.com.cn\n"
            "2. Find your references\n"
            "3. Export as RIS or BibTeX\n"
            "4. Place the exported file(s) in the import directory"
        ),
        "note": ".wd is a proprietary binary format. Export from the website instead.",
    },
    "weipu": {
        "name": "Weipu (CQVIP)",
        "steps": (
            "1. Log in to https://www.cqvip.com\n"
            "2. Find your references\n"
            "3. Export as RIS or BibTeX\n"
            "4. Place the exported file(s) in the import directory"
        ),
        "note": ".vip is a proprietary binary format. Export from the website instead.",
    },
    "noteexpress": {
        "name": "NoteExpress",
        "steps": (
            "1. Open your NoteExpress library\n"
            "2. Select references -> File -> Export\n"
            "3. Choose RIS, XML, or CSV format\n"
            "4. Place the exported file(s) in the import directory"
        ),
        "note": "NoteExpress supports RIS, XML, and CSV export.",
    },
    "zotero": {
        "name": "Zotero",
        "steps": (
            "1. Select references in Zotero\n"
            "2. Right-click -> Export Items\n"
            "3. Choose RIS or BibTeX format\n"
            "4. Place the exported file(s) in the import directory"
        ),
        "note": "Zotero supports direct RIS/BibTeX export.",
    },
}


class ImportStats:
    """Track import statistics."""

    def __init__(self) -> None:
        self.files_scanned: int = 0
        self.files_imported: int = 0
        self.files_failed: int = 0
        self.records_imported: int = 0
        self.skipped_unsupported: int = 0
        self.format_counts: dict[str, int] = {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "files_scanned": self.files_scanned,
            "files_imported": self.files_imported,
            "files_failed": self.files_failed,
            "records_imported": self.records_imported,
            "skipped_unsupported": self.skipped_unsupported,
            "format_counts": self.format_counts,
        }


class ImportHub:
    """Unified import hub: scan, detect, import, track."""

    def __init__(self, config: ImportHubConfig | None = None) -> None:
        self.config = config or ImportHubConfig()
        self.import_dir = Path(self.config.import_dir).expanduser()
        self.stats = ImportStats()

    def scan_and_import(self, target_dir: Path | None = None) -> list[ImportedRecord]:
        """Scan the import directory (or target_dir) and import all supported files."""
        scan_dir = target_dir or self.import_dir
        if not scan_dir.exists():
            logger.warning("Import directory does not exist: %s", scan_dir)
            return []

        all_records: list[ImportedRecord] = []
        supported_exts = set(self.config.supported_export_formats)

        for file_path in sorted(scan_dir.iterdir()):
            if not file_path.is_file():
                continue
            self.stats.files_scanned += 1

            ext = file_path.suffix.lower()
            if ext not in supported_exts:
                self.stats.skipped_unsupported += 1
                continue

            importer = get_importer(file_path)
            if importer is None:
                self.stats.skipped_unsupported += 1
                continue

            try:
                records = importer.import_file(file_path)
                if records:
                    self.stats.files_imported += 1
                    self.stats.records_imported += len(records)
                    self.stats.format_counts[ext] = (
                        self.stats.format_counts.get(ext, 0) + len(records)
                    )
                    all_records.extend(records)
                else:
                    self.stats.files_failed += 1
            except Exception:
                logger.exception("Failed to import file: %s", file_path)
                self.stats.files_failed += 1

        logger.info(
            "Import complete: %d files scanned, %d imported, %d records total",
            self.stats.files_scanned,
            self.stats.files_imported,
            self.stats.records_imported,
        )
        return all_records

    def import_single(self, file_path: Path) -> list[ImportedRecord]:
        """Import a single file and update stats."""
        file_path = Path(file_path)
        self.stats.files_scanned += 1

        importer = get_importer(file_path)
        if importer is None:
            self.stats.skipped_unsupported += 1
            logger.warning("No importer found for: %s", file_path)
            return []

        try:
            records = importer.import_file(file_path)
            if records:
                self.stats.files_imported += 1
                self.stats.records_imported += len(records)
                ext = file_path.suffix.lower()
                self.stats.format_counts[ext] = (
                    self.stats.format_counts.get(ext, 0) + len(records)
                )
            else:
                self.stats.files_failed += 1
            return records
        except Exception:
            logger.exception("Failed to import: %s", file_path)
            self.stats.files_failed += 1
            return []

    def get_stats(self) -> ImportStats:
        return self.stats

    @staticmethod
    def get_guide(name: str) -> dict[str, str] | None:
        """Return the import guide for a given tool name, or None."""
        return IMPORT_GUIDES.get(name.lower())

    @staticmethod
    def list_guides() -> list[str]:
        """Return list of available guide names."""
        return list(IMPORT_GUIDES.keys())
