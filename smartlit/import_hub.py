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
    reference_text_encoding,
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
    "xiaolvjing": {
        "name": "XiaoLvJing",
        "steps": (
            "1. Open XiaoLvJing and select references\n"
            "2. Click Export -> Choose RIS or BibTeX format\n"
            "3. Save the exported file(s)\n"
            "4. Place the exported file(s) in the import directory"
        ),
        "note": "XiaoLvJing supports RIS/BibTeX export.",
    },
    "doc2x": {
        "name": "Doc2x",
        "steps": (
            "1. Process your documents in Doc2x\n"
            "2. Export the results as JSON or Markdown\n"
            "3. Place the exported file(s) in the import directory\n"
            "4. SmartLit will auto-detect the Doc2x format"
        ),
        "note": "Doc2x outputs structured JSON/Markdown.",
    },
    "citavi": {
        "name": "Citavi",
        "steps": (
            "1. Open your Citavi project\n"
            "2. Select references -> File -> Export\n"
            "3. Choose RIS, BibTeX, or XML format\n"
            "4. Place the exported file(s) in the import directory"
        ),
        "note": "Citavi supports RIS, BibTeX, and XML export.",
    },
    "paperpile": {
        "name": "Paperpile",
        "steps": (
            "1. Open Paperpile and select references\n"
            "2. Click Export -> Choose RIS or BibTeX format\n"
            "3. The file will be downloaded automatically\n"
            "4. Place the downloaded file(s) in the import directory"
        ),
        "note": "Paperpile supports RIS and BibTeX export.",
    },
    "readcube": {
        "name": "ReadCube (Papers)",
        "steps": (
            "1. Open ReadCube/Papers and select references\n"
            "2. File -> Export -> Choose RIS or BibTeX format\n"
            "3. Save the exported file(s)\n"
            "4. Place the exported file(s) in the import directory"
        ),
        "note": "ReadCube (Papers) supports RIS and BibTeX export.",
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

    def scan_and_import(self, target_dir: Path | None = None, recursive: bool = False) -> list[ImportedRecord]:
        """Scan the import directory (or target_dir) and import all supported files.

        Args:
            target_dir: Directory to scan. Defaults to configured import_dir.
            recursive: If True, scan subdirectories recursively.
        """
        scan_dir = target_dir or self.import_dir
        if not scan_dir.exists():
            logger.warning("Import directory does not exist: %s", scan_dir)
            return []

        all_records: list[ImportedRecord] = []
        supported_exts = set(self.config.supported_export_formats)
        exclude_dirs = {".git", "node_modules", "__pycache__", ".venv"}

        if recursive:
            all_files = []
            for f in scan_dir.rglob("*"):
                # Skip files inside excluded directories
                rel = f.relative_to(scan_dir)
                if any(part in exclude_dirs for part in rel.parts):
                    continue
                if f.is_file():
                    all_files.append(f)
            file_iter = sorted(all_files)
        else:
            file_iter = sorted(f for f in scan_dir.iterdir() if f.is_file())

        for file_path in file_iter:
            if not file_path.is_file():
                continue
            self.stats.files_scanned += 1

            ext = file_path.suffix.lower()

            # Non-native format guidance for .wd/.vip
            if ext in (".wd", ".vip"):
                source = "wanfang" if ext == ".wd" else "weipu"
                guide = IMPORT_GUIDES.get(source)
                if guide:
                    logger.info(
                        "Non-native format detected: %s (%s). %s",
                        file_path.name, ext, guide["note"],
                    )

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

    @staticmethod
    def show_guide(software: str) -> str:
        """Return formatted guide text for a given software name."""
        guide = IMPORT_GUIDES.get(software.lower())
        if guide is None:
            available = ", ".join(IMPORT_GUIDES.keys())
            return f"No guide found for '{software}'. Available: {available}"
        lines = [
            f"# {guide['name']} - Export Guide",
            "",
            guide["steps"],
            "",
            f"Note: {guide['note']}",
        ]
        return "\n".join(lines)

    @staticmethod
    def discover() -> dict[str, dict[str, str]]:
        """Auto-discover installed literature management software databases.

        Returns a dict of software name -> {path, status, note}.
        """
        import os
        discoveries: dict[str, dict[str, str]] = {}
        home = Path.home()

        # Zotero
        zotero_db = home / "Zotero" / "zotero.sqlite"
        if zotero_db.exists():
            discoveries["zotero"] = {
                "path": str(zotero_db),
                "status": "found",
                "note": "Direct SQLite read supported via zotero_connector.py",
            }
        else:
            discoveries["zotero"] = {
                "path": "",
                "status": "not_found",
                "note": "Install Zotero or export to RIS/BibTeX",
            }

        # Mendeley (v2+ no local DB, check common export locations)
        mendeley_dir = home / "AppData" / "Local" / "Mendeley Ltd" / "Mendeley Desktop"
        if mendeley_dir.exists():
            discoveries["mendeley"] = {
                "path": str(mendeley_dir),
                "status": "found",
                "note": "Mendeley v2+ has no local DB. Use export feature.",
            }
        else:
            discoveries["mendeley"] = {
                "path": "",
                "status": "not_found",
                "note": "Install Mendeley or export references to RIS/BibTeX",
            }

        # EndNote (check common library locations)
        endnote_paths = [
            home / "Documents" / "My EndNote Library.enl",
            home / "Documents" / "EndNote" / "My EndNote Library.enl",
        ]
        endnote_found = any(p.exists() for p in endnote_paths)
        discoveries["endnote"] = {
            "path": str(next((p for p in endnote_paths if p.exists()), "")),
            "status": "found" if endnote_found else "not_found",
            "note": ".enl cannot be read directly. Export to RIS/BibTeX/XML.",
        }

        # XiaoLvJing (小绿鲸)
        xlvj_dir = home / "AppData" / "Local" / "XiaoLvJing"
        discoveries["xiaolvjing"] = {
            "path": str(xlvj_dir) if xlvj_dir.exists() else "",
            "status": "found" if xlvj_dir.exists() else "not_found",
            "note": "Export references to RIS/BibTeX from XiaoLvJing.",
        }

        return discoveries

    @staticmethod
    def detect_format(file_path: Path) -> str | None:
        """Detect file format by magic number / content heuristics.

        Returns format name (e.g. 'ris', 'bibtex', 'xml', 'csv') or None.
        """
        file_path = Path(file_path)
        if not file_path.exists():
            return None

        try:
            with file_path.open(encoding=reference_text_encoding(file_path), errors="replace") as f:
                head = f.read(512)
        except Exception:
            return None

        head_stripped = head.strip()

        # RIS: starts with "TY  -" or similar
        if head_stripped.startswith("TY  -") or "\nTY  -" in head[:256]:
            return "ris"

        # BibTeX: starts with @
        if head_stripped.startswith("@"):
            return "bibtex"

        # XML: starts with <?xml or <mods or <records
        if head_stripped.startswith("<?xml") or head_stripped.startswith("<mods") or head_stripped.startswith("<records"):
            return "xml"

        # ENW (EndNote): favor explicit tags over a comma heuristic.
        if head_stripped.startswith(("%0", "%A")):
            return "enw"

        # CSV: detect comma or tab separation
        first_line = head_stripped.split("\n")[0] if "\n" in head_stripped else head_stripped[:200]
        comma_count = first_line.count(",")
        tab_count = first_line.count("\t")
        if comma_count >= 3 or tab_count >= 3:
            return "csv"

        return None

