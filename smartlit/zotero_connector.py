"""Zotero database connector for SmartLit.

Provides auto-discovery and direct SQLite reading of a local Zotero library,
with a fallback to manual BibTeX export instructions when the database cannot
be opened (e.g. Zotero is running and the DB is locked).
"""

from __future__ import annotations

import os
import platform
import re
import sqlite3
from pathlib import Path
from typing import Any

from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.zotero_connector")

# Zotero itemTypeID -> BibTeX entry type
_ITEM_TYPE_TO_BIBTEX: dict[str, str] = {
    "journalArticle": "article",
    "book": "book",
    "bookSection": "incollection",
    "conferencePaper": "inproceedings",
    "thesis": "phdthesis",
    "report": "techreport",
    "webpage": "misc",
    "magazineArticle": "article",
    "newspaperArticle": "article",
    "patent": "patent",
    "manuscript": "unpublished",
    "presentation": "misc",
}

# Fields we care about (queried from DB at runtime, but used for mapping)
_TARGET_FIELDS = {"title", "date", "DOI", "abstractNote", "url", "ISBN", "ISSN", "volume", "issue", "pages", "publisher", "place"}


class ZoteroConnectorError(Exception):
    """Base exception for Zotero connector issues."""


class ZoteroDatabaseLockedError(ZoteroConnectorError):
    """Raised when Zotero's database is locked by a running Zotero instance."""


class ZoteroConnector:
    """Connect to a local Zotero SQLite database and extract paper metadata.

    Uses a dual-path strategy:
      - Primary: auto-read from SQLite (fast, no user interaction)
      - Fallback: if auto-read fails, provide manual BibTeX export instructions
    """

    def __init__(
        self,
        db_path: str | Path | None = None,
        storage_path: str | Path | None = None,
        auto_discover: bool = True,
    ) -> None:
        self._db_path: Path | None = Path(db_path) if db_path else None
        self._storage_path: Path | None = Path(storage_path) if storage_path else None
        self._auto_discover = auto_discover
        self._connection: sqlite3.Connection | None = None
        self._field_map: dict[int, str] | None = None
        self._item_types: dict[int, str] | None = None

    # ── Discovery ──────────────────────────────────────────────────

    def discover(self) -> Path | None:
        """Auto-discover the Zotero SQLite database location.

        Checks an explicit *db_path* first, then probes platform-specific
        default locations.  Returns the resolved ``Path`` or ``None``.
        """
        if self._db_path and self._db_path.exists():
            logger.info("Using explicit Zotero db_path: %s", self._db_path)
            return self._db_path

        if not self._auto_discover:
            return None

        candidates = self._platform_candidates()
        for candidate in candidates:
            if candidate.exists():
                logger.info("Discovered Zotero database: %s", candidate)
                self._db_path = candidate
                return candidate

        logger.warning("Could not auto-discover Zotero database")
        return None

    def _platform_candidates(self) -> list[Path]:
        """Return a list of candidate paths for the current platform."""
        system = platform.system()
        candidates: list[Path] = []

        if system == "Windows":
            appdata = os.environ.get("APPDATA", "")
            localappdata = os.environ.get("LOCALAPPDATA", "")
            if appdata:
                base = Path(appdata) / "Zotero" / "Zotero" / "Profiles"
                if base.exists():
                    candidates.extend(base.glob("*/zotero.sqlite"))
            if localappdata:
                base = Path(localappdata) / "Zotero"
                if base.exists():
                    candidates.extend(base.glob("*/zotero.sqlite"))
                    direct = base / "zotero.sqlite"
                    if direct not in candidates:
                        candidates.append(direct)
        elif system == "Darwin":
            home = Path.home()
            base = home / "Library" / "Application Support" / "Zotero" / "Profiles"
            if base.exists():
                candidates.extend(base.glob("*/zotero.sqlite"))
        elif system == "Linux":
            home = Path.home()
            base = home / ".zotero" / "zotero"
            if base.exists():
                candidates.extend(base.glob("*/zotero.sqlite"))

        return candidates

    # ── Connection helpers ─────────────────────────────────────────

    def _connect(self) -> sqlite3.Connection:
        """Open (or reuse) a read-only SQLite connection to the Zotero DB.

        Raises ``ZoteroDatabaseLockedError`` when the database is locked.
        """
        if self._connection is not None:
            return self._connection

        db = self.discover()
        if db is None:
            raise ZoteroConnectorError(
                "Zotero database not found. Provide an explicit db_path or "
                "export a BibTeX file manually from Zotero."
            )

        try:
            # uri=True allows opening read-only via URI parameter
            conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            if "locked" in msg or "busy" in msg:
                raise ZoteroDatabaseLockedError(
                    "Zotero database is locked. Close Zotero before running SmartLit, "
                    "or export a BibTeX file manually."
                ) from exc
            raise

        self._connection = conn
        return conn

    def _ensure_field_map(self, conn: sqlite3.Connection) -> dict[int, str]:
        """Build and cache fieldID -> fieldName mapping from the *fields* table."""
        if self._field_map is not None:
            return self._field_map
        try:
            rows = conn.execute("SELECT fieldID, fieldName FROM fields").fetchall()
            self._field_map = {row["fieldID"]: row["fieldName"] for row in rows}
        except sqlite3.OperationalError:
            self._field_map = {}
        return self._field_map

    def _ensure_item_types(self, conn: sqlite3.Connection) -> dict[int, str]:
        """Build and cache itemTypeID -> typeName mapping."""
        if self._item_types is not None:
            return self._item_types
        try:
            rows = conn.execute("SELECT itemTypeID, typeName FROM itemTypes").fetchall()
            self._item_types = {row["itemTypeID"]: row["typeName"] for row in rows}
        except sqlite3.OperationalError:
            self._item_types = {}
        return self._item_types

    # ── Storage path resolution ────────────────────────────────────

    def _resolve_storage_path(self, conn: sqlite3.Connection | None = None) -> Path | None:
        """Determine the Zotero data directory (containing ``storage/``).

        Priority: explicit config > DB settings table > platform default.
        """
        if self._storage_path and self._storage_path.exists():
            return self._storage_path

        # Try reading from the settings table
        if conn is not None:
            try:
                row = conn.execute(
                    "SELECT value FROM settings WHERE setting='storagePath'"
                ).fetchone()
                if row:
                    p = Path(row["value"])
                    if p.exists():
                        self._storage_path = p
                        return p
            except sqlite3.OperationalError:
                pass

        # Platform defaults
        home = Path.home()
        defaults = [home / "Zotero"]
        system = platform.system()
        if system == "Windows":
            localappdata = os.environ.get("LOCALAPPDATA", "")
            if localappdata:
                defaults.insert(0, Path(localappdata) / "Zotero")

        for d in defaults:
            if d.exists():
                self._storage_path = d
                return d

        return None

    def _resolve_attachment_path(
        self,
        attachment_path: str,
        attachment_key: str,
        conn: sqlite3.Connection,
    ) -> Path | None:
        """Convert an attachment *path* value to an absolute filesystem path.

        Handles Zotero's ``storage:`` prefix as well as plain relative/absolute
        paths.
        """
        if not attachment_path:
            return None

        # storage: prefix → resolve relative to the Zotero data dir
        if attachment_path.startswith("storage:"):
            filename = attachment_path[len("storage:"):]
            storage_root = self._resolve_storage_path(conn)
            if storage_root is None:
                return None
            resolved = storage_root / "storage" / attachment_key / filename
            return resolved if resolved.exists() else None

        # Plain absolute path
        p = Path(attachment_path)
        if p.is_absolute():
            return p if p.exists() else None

        # Relative path — try relative to data dir
        storage_root = self._resolve_storage_path(conn)
        if storage_root is not None:
            resolved = storage_root / attachment_path
            if resolved.exists():
                return resolved

        return None

    # ── Public API ─────────────────────────────────────────────────

    def get_libraries(self) -> list[dict[str, Any]]:
        """List available Zotero libraries.

        Returns a list of dicts with keys ``library_id``, ``name``, ``type``.
        """
        conn = self._connect()
        libraries: list[dict[str, Any]] = []

        # Personal library (libraryID=1 in Zotero)
        try:
            # Check if any items exist with libraryID
            sample = conn.execute(
                "SELECT DISTINCT libraryID FROM items LIMIT 1"
            ).fetchone()
            has_library_col = sample is not None
        except sqlite3.OperationalError:
            has_library_col = False

        if has_library_col:
            # Gather unique libraryIDs
            rows = conn.execute(
                "SELECT DISTINCT libraryID FROM items ORDER BY libraryID"
            ).fetchall()
            lib_ids = [r["libraryID"] for r in rows]

            # Try to get names from 'groups' table
            group_names: dict[int, str] = {}
            try:
                for g in conn.execute("SELECT groupID, name FROM groups").fetchall():
                    group_names[g["groupID"]] = g["name"]
            except sqlite3.OperationalError:
                pass

            for lid in lib_ids:
                if lid == 1:
                    name = "Personal Library"
                    lib_type = "user"
                elif lid in group_names:
                    name = group_names[lid]
                    lib_type = "group"
                else:
                    name = f"Library {lid}"
                    lib_type = "unknown"
                libraries.append(
                    {"library_id": str(lid), "name": name, "type": lib_type}
                )
        else:
            # No libraryID column or single library — assume personal
            libraries.append(
                {"library_id": "1", "name": "Personal Library", "type": "user"}
            )

        return libraries

    def get_papers(self, library_id: str | None = None) -> list[dict[str, Any]]:
        """Return papers from the Zotero database.

        Each paper is a dict with keys:
        ``item_id``, ``key``, ``title``, ``year``, ``doi``, ``authors``,
        ``item_type``, ``pdf_path``, ``date_added``, ``library_id``.
        """
        conn = self._connect()
        field_map = self._ensure_field_map(conn)
        item_types = self._ensure_item_types(conn)

        # Build reverse map: fieldName -> fieldID
        name_to_fid = {v: k for k, v in field_map.items()}

        # Determine excluded item type IDs (attachments, notes)
        exclude_type_names = {"attachment", "note"}
        exclude_type_ids = {tid for tid, tname in item_types.items() if tname in exclude_type_names}

        # Fetch candidate items
        if library_id is not None:
            try:
                items_rows = conn.execute(
                    "SELECT itemID, itemTypeID, key, dateAdded FROM items WHERE libraryID=?",
                    (int(library_id),),
                ).fetchall()
            except sqlite3.OperationalError:
                # No libraryID column — return all
                items_rows = conn.execute(
                    "SELECT itemID, itemTypeID, key, dateAdded FROM items"
                ).fetchall()
        else:
            items_rows = conn.execute(
                "SELECT itemID, itemTypeID, key, dateAdded FROM items"
            ).fetchall()

        # Filter out non-paper types
        paper_rows = [r for r in items_rows if r["itemTypeID"] not in exclude_type_ids]

        # Pre-load metadata (title, date, DOI, etc.)
        metadata: dict[int, dict[str, str]] = {}
        if name_to_fid:
            target_fids = [fid for fname, fid in name_to_fid.items() if fname in _TARGET_FIELDS]
            if target_fids:
                placeholders = ",".join("?" * len(target_fids))
                meta_rows = conn.execute(
                    f"SELECT itemID, fieldID, valueID FROM itemData WHERE fieldID IN ({placeholders})",
                    target_fids,
                ).fetchall()
                value_ids = {r["valueID"] for r in meta_rows}
                values: dict[int, str] = {}
                if value_ids:
                    vph = ",".join("?" * len(value_ids))
                    for vr in conn.execute(
                        f"SELECT valueID, value FROM itemDataValues WHERE valueID IN ({vph})",
                        list(value_ids),
                    ).fetchall():
                        values[vr["valueID"]] = vr["value"]

                for mr in meta_rows:
                    fname = field_map.get(mr["fieldID"], "")
                    val = values.get(mr["valueID"], "")
                    if fname and val:
                        metadata.setdefault(mr["itemID"], {})[fname] = val

        # Pre-load authors
        authors_map: dict[int, list[str]] = {}
        author_rows = conn.execute(
            "SELECT ic.itemID, c.firstName, c.lastName, c.name "
            "FROM itemCreators ic JOIN creators c ON ic.creatorID=c.creatorID "
            "ORDER BY ic.itemID, ic.orderIndex"
        ).fetchall()
        for ar in author_rows:
            first = ar["firstName"] or ""
            last = ar["lastName"] or ""
            name = ar["name"] or ""
            if name:
                display = name
            elif first and last:
                display = f"{last}, {first}"
            else:
                display = first or last
            if display:
                authors_map.setdefault(ar["itemID"], []).append(display)

        # Pre-load PDF attachments
        pdf_map: dict[int, str] = {}
        pdf_map_key: dict[int, str] = {}
        att_rows = conn.execute(
            "SELECT ia.parentItemID, ia.path, i.key "
            "FROM itemAttachments ia "
            "JOIN items i ON ia.itemID=i.itemID "
            "WHERE ia.contentType='application/pdf'"
        ).fetchall()
        for att in att_rows:
            pid = att["parentItemID"]
            if pid and pid not in pdf_map:
                pdf_map[pid] = att["path"] or ""
                pdf_map_key[pid] = att["key"] or ""

        # Assemble result
        results: list[dict[str, Any]] = []
        for item in paper_rows:
            iid = item["itemID"]
            meta = metadata.get(iid, {})

            year = None
            date_val = meta.get("date", "")
            if date_val:
                m = re.search(r"(\d{4})", date_val)
                if m:
                    year = m.group(1)

            # Resolve PDF path
            pdf_path: Path | None = None
            if iid in pdf_map:
                pdf_path = self._resolve_attachment_path(
                    pdf_map[iid], pdf_map_key.get(iid, ""), conn
                )

            results.append(
                {
                    "item_id": iid,
                    "key": item["key"] or "",
                    "title": meta.get("title", ""),
                    "year": year,
                    "doi": meta.get("DOI"),
                    "authors": authors_map.get(iid, []),
                    "item_type": item_types.get(item["itemTypeID"], "unknown"),
                    "pdf_path": pdf_path,
                    "date_added": item["dateAdded"] or "",
                    "library_id": str(library_id) if library_id else "1",
                }
            )

        logger.info("Retrieved %d papers from Zotero database", len(results))
        return results

    def export_bibtex(
        self,
        library_id: str | None = None,
        output_path: Path | None = None,
    ) -> Path | None:
        """Export papers to a BibTeX file.

        Returns the ``Path`` to the written file, or ``None`` if there are no
        papers.
        """
        papers = self.get_papers(library_id)
        if not papers:
            logger.warning("No papers to export")
            return None

        entries: list[str] = []
        for paper in papers:
            entry = self._paper_to_bibtex(paper)
            if entry:
                entries.append(entry)

        if not entries:
            return None

        bibtex_content = "\n\n".join(entries) + "\n"

        if output_path is None:
            output_path = Path("zotero_export.bib")
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(bibtex_content, encoding="utf-8")
        logger.info("Exported %d BibTeX entries to %s", len(entries), output_path)
        return output_path

    def get_manual_export_instructions(self) -> str:
        """Return step-by-step instructions for manually exporting from Zotero."""
        return (
            "Manual BibTeX export from Zotero:\n"
            "  1. Open Zotero\n"
            "  2. Select the library or collection you want to export\n"
            "  3. Select all items (Ctrl+A / Cmd+A)\n"
            "  4. Right-click → Export Items…\n"
            "  5. Choose 'BibTeX' format\n"
            "  6. Save the .bib file\n"
            "  7. Provide the file path to SmartLit via config or CLI"
        )

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    # ── Internal helpers ───────────────────────────────────────────

    @staticmethod
    def _paper_to_bibtex(paper: dict[str, Any]) -> str:
        """Format a single paper dict as a BibTeX entry string."""
        entry_type = _ITEM_TYPE_TO_BIBTEX.get(paper.get("item_type", ""), "misc")
        cite_key = paper.get("key") or f"item{paper.get('item_id', 'unknown')}"

        fields: list[str] = []
        title = paper.get("title", "")
        if title:
            fields.append(f"  title = {{{title}}}")

        authors = paper.get("authors", [])
        if authors:
            fields.append(f"  author = {{{' and '.join(authors)}}}")

        year = paper.get("year")
        if year:
            fields.append(f"  year = {{{year}}}")

        doi = paper.get("doi")
        if doi:
            fields.append(f"  doi = {{{doi}}}")

        field_str = ",\n".join(fields)
        return f"@{entry_type}{{{cite_key},\n{field_str}\n}}"

    def __enter__(self) -> "ZoteroConnector":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()
