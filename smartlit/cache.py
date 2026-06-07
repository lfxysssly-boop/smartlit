"""SQLite-backed AI extraction cache for SmartLit."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any

from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.cache")


class AICache:
    """Cache AI extraction results keyed by (file_id, model, prompt_hash, granularity).

    Uses SQLite for persistent storage with permanent TTL (no expiry).
    """

    def __init__(self, db_path: str = "smartlit_cache.db") -> None:
        """Create SQLite connection and initialise the cache table."""
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self) -> None:
        """Create the ai_cache table and indexes."""
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS ai_cache (
                file_id    TEXT NOT NULL,
                model      TEXT NOT NULL,
                prompt_hash TEXT NOT NULL,
                granularity TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at  TEXT NOT NULL,
                PRIMARY KEY (file_id, model, prompt_hash, granularity)
            );

            CREATE INDEX IF NOT EXISTS idx_ai_cache_file_id
                ON ai_cache(file_id);
            """
        )
        self._conn.commit()

    # ---- public API -------------------------------------------------

    def get(
        self,
        file_id: str,
        model: str,
        prompt_hash: str,
        granularity: str,
    ) -> dict[str, Any] | None:
        """Return cached result dict or None on miss."""
        cursor = self._conn.execute(
            """
            SELECT result_json FROM ai_cache
            WHERE file_id = ? AND model = ? AND prompt_hash = ? AND granularity = ?
            """,
            (file_id, model, prompt_hash, granularity),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return json.loads(row["result_json"])

    def put(
        self,
        file_id: str,
        model: str,
        prompt_hash: str,
        granularity: str,
        result: dict[str, Any],
    ) -> None:
        """Store an extraction result. Overwrites on conflict."""
        now = datetime.now().isoformat()
        self._conn.execute(
            """
            INSERT INTO ai_cache (file_id, model, prompt_hash, granularity, result_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(file_id, model, prompt_hash, granularity)
            DO UPDATE SET result_json = excluded.result_json,
                          created_at  = excluded.created_at
            """,
            (file_id, model, prompt_hash, granularity, json.dumps(result, ensure_ascii=False), now),
        )
        self._conn.commit()
        logger.info(f"Cached AI result for file_id={file_id} model={model} granularity={granularity}")

    def stats(self) -> dict[str, Any]:
        """Return cache statistics: total entries, per-model counts, total size bytes."""
        total = self._conn.execute("SELECT COUNT(*) AS cnt FROM ai_cache").fetchone()["cnt"]
        by_model_rows = self._conn.execute(
            "SELECT model, COUNT(*) AS cnt FROM ai_cache GROUP BY model"
        ).fetchall()
        by_model = {row["model"]: row["cnt"] for row in by_model_rows}

        size_row = self._conn.execute(
            "SELECT COALESCE(SUM(LENGTH(result_json)), 0) AS total_bytes FROM ai_cache"
        ).fetchone()

        return {
            "total_entries": total,
            "by_model": by_model,
            "total_bytes": size_row["total_bytes"],
        }

    def close(self) -> None:
        """Close the database connection."""
        self._conn.close()
