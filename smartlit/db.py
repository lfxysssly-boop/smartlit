"""SQLite state database for SmartLit."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from smartlit.models import LiteratureRecord, ProcessingStatus


class Database:
    """SQLite-backed state database for literature records."""

    def __init__(self, db_path: str = "smartlit.db") -> None:
        """Create SQLite connection, enable row_factory, init tables."""
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self) -> None:
        """Create records table and indexes."""
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS records (
                file_id TEXT PRIMARY KEY,
                original_path TEXT NOT NULL,
                file_hash TEXT NOT NULL UNIQUE,
                title TEXT,
                authors TEXT,
                year INTEGER,
                doi TEXT,
                status TEXT DEFAULT 'pending',
                mineru_output_path TEXT,
                ai_output_path TEXT,
                obsidian_note_path TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_records_file_hash
                ON records(file_hash);

            CREATE INDEX IF NOT EXISTS idx_records_status
                ON records(status);
            """
        )
        # Phase 4: Migration - add new columns if missing
        try:
            self._conn.execute("ALTER TABLE records ADD COLUMN category TEXT")
        except sqlite3.OperationalError:
            pass
        try:
            self._conn.execute("ALTER TABLE records ADD COLUMN classification_confidence REAL")
        except sqlite3.OperationalError:
            pass
        try:
            self._conn.execute("ALTER TABLE records ADD COLUMN classification_method TEXT")
        except sqlite3.OperationalError:
            pass
        try:
            self._conn.execute("ALTER TABLE records ADD COLUMN last_stage TEXT")
        except sqlite3.OperationalError:
            pass
        # Phase 1: Quality assessment columns
        try:
            self._conn.execute("ALTER TABLE records ADD COLUMN quality_score INTEGER")
        except sqlite3.OperationalError:
            pass
        try:
            self._conn.execute("ALTER TABLE records ADD COLUMN quality_issues TEXT")
        except sqlite3.OperationalError:
            pass
        try:
            self._conn.execute("ALTER TABLE records ADD COLUMN needs_review BOOLEAN DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        # Phase 3 T3.1: Multi-dimensional classification columns
        try:
            self._conn.execute("ALTER TABLE records ADD COLUMN research_tags TEXT")
        except sqlite3.OperationalError:
            pass
        try:
            self._conn.execute("ALTER TABLE records ADD COLUMN archive_folder TEXT")
        except sqlite3.OperationalError:
            pass

        self._conn.commit()

    def upsert_record(self, record: LiteratureRecord) -> None:
        """Insert or update a record. Serializes fields for storage."""
        now = datetime.now().isoformat()
        self._conn.execute(
            """
            INSERT INTO records (
                file_id, original_path, file_hash, title, authors,
                year, doi, status, mineru_output_path, ai_output_path,
                obsidian_note_path, error_message, created_at, updated_at,
                category, classification_confidence, classification_method, last_stage,
                quality_score, quality_issues, needs_review, research_tags, archive_folder
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(file_id) DO UPDATE SET
                original_path = excluded.original_path,
                file_hash = excluded.file_hash,
                title = excluded.title,
                authors = excluded.authors,
                year = excluded.year,
                doi = excluded.doi,
                status = excluded.status,
                mineru_output_path = excluded.mineru_output_path,
                ai_output_path = excluded.ai_output_path,
                obsidian_note_path = excluded.obsidian_note_path,
                error_message = excluded.error_message,
                updated_at = excluded.updated_at,
                category = excluded.category,
                classification_confidence = excluded.classification_confidence,
                classification_method = excluded.classification_method,
                last_stage = excluded.last_stage,
                quality_score = excluded.quality_score,
                quality_issues = excluded.quality_issues,
                needs_review = excluded.needs_review,
                research_tags = excluded.research_tags,
                archive_folder = excluded.archive_folder
            """,
            (
                record.file_id,
                str(record.original_path),
                record.file_hash,
                record.title,
                json.dumps(record.authors),
                record.year,
                record.doi,
                record.status.value,
                str(record.mineru_output_path) if record.mineru_output_path else None,
                str(record.ai_output_path) if record.ai_output_path else None,
                str(record.obsidian_note_path) if record.obsidian_note_path else None,
                record.error_message,
                record.created_at.isoformat(),
                now,
                record.category, record.classification_confidence, record.classification_method, record.last_stage,
                record.quality_score, json.dumps(record.quality_issues), record.needs_review,
                json.dumps(record.research_tags), record.archive_folder,
            ),
        )
        self._conn.commit()

    def get_record(self, file_id: str) -> LiteratureRecord | None:
        """Retrieve a record by file_id."""
        cursor = self._conn.execute(
            "SELECT * FROM records WHERE file_id = ?", (file_id,)
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return self._row_to_record(row)

    def get_pending_records(self) -> list[LiteratureRecord]:
        """Retrieve all records with status 'pending'."""
        cursor = self._conn.execute(
            "SELECT * FROM records WHERE status = ?",
            (ProcessingStatus.PENDING.value,),
        )
        return [self._row_to_record(row) for row in cursor.fetchall()]

    def update_status(
        self,
        file_id: str,
        status: ProcessingStatus,
        error_message: str | None = None,
        category: str | None = None,
    ) -> None:
        """Update record status, error_message, and optionally category."""
        if category is not None:
            self._conn.execute(
                """
                UPDATE records
                SET status = ?, error_message = ?, category = ?, updated_at = ?
                WHERE file_id = ?
                """,
                (status.value, error_message, category, datetime.now().isoformat(), file_id),
            )
        else:
            self._conn.execute(
                """
                UPDATE records
                SET status = ?, error_message = ?, updated_at = ?
                WHERE file_id = ?
                """,
                (status.value, error_message, datetime.now().isoformat(), file_id),
            )
        self._conn.commit()

    def set_classification(
        self, file_id: str, category: str, method: str, confidence: float | None,
    ) -> bool:
        """Update classification only, leaving note links and status untouched."""
        cursor = self._conn.execute(
            """UPDATE records SET category = ?, classification_method = ?,
                      classification_confidence = ?, updated_at = ?
               WHERE file_id = ? AND status = ?""",
            (category, method, confidence, datetime.now().isoformat(),
             file_id, ProcessingStatus.COMPLETED.value),
        )
        self._conn.commit()
        return cursor.rowcount > 0

    def exists_by_hash(self, file_hash: str) -> bool:
        """Check whether a record with the given hash exists."""
        cursor = self._conn.execute(
            "SELECT 1 FROM records WHERE file_hash = ?", (file_hash,)
        )
        return cursor.fetchone() is not None

    def _row_to_record(self, row: sqlite3.Row) -> LiteratureRecord:
        """Convert a sqlite3.Row to a LiteratureRecord."""
        return LiteratureRecord(
            file_id=row["file_id"],
            original_path=Path(row["original_path"]),
            file_hash=row["file_hash"],
            title=row["title"],
            authors=json.loads(row["authors"]) if row["authors"] else [],
            year=row["year"],
            doi=row["doi"],
            status=ProcessingStatus(row["status"]),
            mineru_output_path=Path(row["mineru_output_path"]) if row["mineru_output_path"] else None,
            ai_output_path=Path(row["ai_output_path"]) if row["ai_output_path"] else None,
            obsidian_note_path=Path(row["obsidian_note_path"]) if row["obsidian_note_path"] else None,
            error_message=row["error_message"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            category=row["category"],
            classification_confidence=row["classification_confidence"],
            classification_method=row["classification_method"],
            last_stage=row["last_stage"],
            quality_score=row["quality_score"],
            quality_issues=json.loads(row["quality_issues"]) if row["quality_issues"] else [],
            needs_review=bool(row["needs_review"]),
            research_tags=json.loads(row["research_tags"]) if row["research_tags"] else [],
            archive_folder=row["archive_folder"],
        )

    def get_failed_records(self) -> list[LiteratureRecord]:
        """Retrieve all records with status 'failed'."""
        cursor = self._conn.execute(
            "SELECT * FROM records WHERE status = ?",
            (ProcessingStatus.FAILED.value,),
        )
        return [self._row_to_record(row) for row in cursor.fetchall()]

    def get_records_by_status(self, status: ProcessingStatus) -> list[LiteratureRecord]:
        """Retrieve all records with the given status."""
        cursor = self._conn.execute(
            "SELECT * FROM records WHERE status = ?",
            (status.value,),
        )
        return [self._row_to_record(row) for row in cursor.fetchall()]

    def get_all_records(self) -> list[LiteratureRecord]:
        """Retrieve all records."""
        cursor = self._conn.execute("SELECT * FROM records ORDER BY created_at DESC")
        return [self._row_to_record(row) for row in cursor.fetchall()]

    def get_status_counts(self) -> dict[str, int]:
        """Return counts grouped by status."""
        cursor = self._conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM records GROUP BY status"
        )
        return {row["status"]: row["cnt"] for row in cursor.fetchall()}

    def close(self) -> None:
        """Close the database connection."""
        self._conn.close()
