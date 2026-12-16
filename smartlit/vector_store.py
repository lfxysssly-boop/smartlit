"""Vector store abstraction for SmartLit using ChromaDB.

Provides a thin wrapper around ChromaDB persistent storage so the rest of the
system can manage semantic indexing without depending on Chroma-specific APIs.

Design goals
- Use cached all-MiniLM-L6-v2, otherwise label the offline lexical index
- Keep operations local-only and file-based by default
- Provide safe fallbacks when Chroma is not available
- Thread-safe lazy initialization for concurrent access
- Graceful shutdown to prevent data loss
- Performance tracking (P0-11)
"""

from __future__ import annotations

import atexit
import threading
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from smartlit.retrieval import fragments, lexical_vector, terms
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.vector_store")

_CHROMA_AVAILABLE = True
_CHROMA_IMPORT_ERROR: str | None = None

try:
    import chromadb
    from chromadb.config import Settings as ChromaSettings
except Exception as exc:  # pragma: no cover - import-time safety
    _CHROMA_AVAILABLE = False
    _CHROMA_IMPORT_ERROR = str(exc)
    chromadb = None  # type: ignore[assignment]
    ChromaSettings = None  # type: ignore[assignment]


@dataclass(slots=True)
class IndexStatus:
    """Lightweight status payload for vector store reporting."""

    enabled: bool
    available: bool
    path: str
    collection: str
    count: int
    import_error: str | None = None
    avg_query_ms: float = 0.0
    total_documents: int = 0
    retrieval_mode: str = 'unavailable'

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "available": self.available,
            "path": self.path,
            "collection": self.collection,
            "count": self.count,
            "import_error": self.import_error,
            "avg_query_ms": self.avg_query_ms,
            "total_documents": self.total_documents,
            "retrieval_mode": self.retrieval_mode,
        }


@dataclass
class _PerfStats:
    """Internal performance tracking for VectorStore operations."""

    query_count: int = 0
    total_query_ms: float = 0.0
    add_count: int = 0
    total_add_ms: float = 0.0
    peak_documents: int = 0

    @property
    def avg_query_ms(self) -> float:
        if self.query_count == 0:
            return 0.0
        return round(self.total_query_ms / self.query_count, 1)

    def record_query(self, duration_ms: float) -> None:
        self.query_count += 1
        self.total_query_ms += duration_ms

    def record_add(self, duration_ms: float, doc_count: int) -> None:
        self.add_count += 1
        self.total_add_ms += duration_ms
        if doc_count > self.peak_documents:
            self.peak_documents = doc_count


def _model_cached() -> bool:
    """Do not trigger a network download on first query, write, or status."""
    try:
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        folder = Path(ONNXMiniLM_L6_V2.DOWNLOAD_PATH) / ONNXMiniLM_L6_V2.EXTRACTED_FOLDER_NAME
        return all((folder / name).is_file() for name in (
            "config.json", "model.onnx", "special_tokens_map.json",
            "tokenizer_config.json", "tokenizer.json", "vocab.txt",
        ))
    except (ImportError, AttributeError, OSError):
        return False


@lru_cache(maxsize=1)
def _local_model():
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    return ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])


class VectorStore:
    """Thin ChromaDB wrapper for literature indexing.

    Thread-safe: lazy initialization is protected by a lock.
    Supports batch operations, graceful shutdown, and performance tracking.
    """

    def __init__(
        self,
        store_path: str = "chroma_db",
        collection_name: str = "smartlit_literature",
        batch_size: int = 100,
    ) -> None:
        self._store_path = Path(store_path).expanduser().resolve()
        self._collection_name = collection_name
        self._client: Any | None = None
        self._collection: Any | None = None
        self._lock = threading.Lock()
        self._closed = False
        self._mode = "unavailable"
        self._batch_size = max(1, min(batch_size, 500))
        self._perf = _PerfStats()
        atexit.register(self.close)
        self._atexit_registered = True

    # -- lifecycle -----------------------------------------------------------

    def _ensure_client(self) -> None:
        if not _CHROMA_AVAILABLE:
            raise ImportError(
                "ChromaDB is not available: %s" % (_CHROMA_IMPORT_ERROR or "unknown error")
            )
        if self._client is not None:
            return
        with self._lock:
            # Double-check after acquiring lock
            if self._client is not None:
                return
            if self._closed:
                raise RuntimeError("VectorStore has been closed")
            self._store_path.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(self._store_path),
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            logger.debug("ChromaDB client initialized at %s", self._store_path)

    def _ensure_collection(self) -> None:
        self._ensure_client()
        if self._collection is not None:
            return
        with self._lock:
            if self._collection is not None:
                return
            if self._closed:
                raise RuntimeError("VectorStore has been closed")
            mode = "semantic" if _model_cached() else "lexical"
            collection = self._client.get_or_create_collection(
                name=self._collection_name,
                metadata={"smartlit_mode": mode},
                embedding_function=None,
            )
            # Never silently mix incompatible vectors. Unlabelled legacy
            # collections used Chroma's all-MiniLM-L6-v2 default.
            self._mode = (collection.metadata or {}).get("smartlit_mode", "semantic")
            self._collection = collection
            logger.debug(
                "ChromaDB collection ready: %s (count=%s)",
                self._collection_name,
                self._collection.count(),
            )

    @property
    def retrieval_mode(self) -> str:
        self._ensure_collection()
        return self._mode

    def _embed(self, documents: list[str]):
        if self._mode == "lexical":
            return [lexical_vector(doc) for doc in documents]
        if self._mode != "semantic" or not _model_cached():
            raise RuntimeError("Semantic index requires the cached Chroma all-MiniLM-L6-v2 model")
        return _local_model()(documents)

    def close(self) -> None:
        """Graceful shutdown: flush any pending operations."""
        with self._lock:
            self._closed = True
            self._collection = None
            self._client = None
        logger.debug("VectorStore closed")

    def __del__(self) -> None:
        """Fallback: ensure resources are released during GC (P0-11)."""
        try:
            self.close()
        except Exception:
            pass  # Never raise during garbage collection

    @property
    def available(self) -> bool:
        return _CHROMA_AVAILABLE

    # -- operations ----------------------------------------------------------

    def count(self) -> int:
        try:
            self._ensure_collection()
            return int(self._collection.count())  # type: ignore[union-attr]
        except Exception:
            logger.debug("VectorStore.count failed", exc_info=True)
            return 0

    def status(self, enabled: bool = True) -> IndexStatus:
        return IndexStatus(
            enabled=enabled,
            available=_CHROMA_AVAILABLE,
            path=str(self._store_path),
            collection=self._collection_name,
            count=self.count(),
            import_error=_CHROMA_IMPORT_ERROR,
            avg_query_ms=self._perf.avg_query_ms,
            total_documents=self._perf.peak_documents,
            retrieval_mode=self._mode,
        )

    def add_documents(
        self,
        ids: Sequence[str],
        documents: Sequence[str],
        metadatas: Sequence[dict[str, Any]] | None = None,
    ) -> int:
        if not ids:
            return 0

        start = time.monotonic()
        total = 0

        # Batch the operation for large sets
        batch_size = min(self._batch_size, max(1, len(ids)))
        for offset in range(0, len(ids), batch_size):
            batch_ids = list(ids[offset:offset + batch_size])
            batch_docs = list(documents[offset:offset + batch_size])

            safe_documents: list[str] = []
            for document in batch_docs:
                if document is None:
                    safe_documents.append("")
                elif not isinstance(document, str):
                    safe_documents.append(str(document))
                else:
                    safe_documents.append(document)

            payload: dict[str, Any] = {
                "ids": batch_ids,
                "documents": safe_documents,
            }
            if metadatas is not None:
                batch_meta = list(metadatas[offset:offset + batch_size])
                payload["metadatas"] = batch_meta

            self._ensure_collection()
            payload["embeddings"] = self._embed(safe_documents)
            self._collection.upsert(**payload)  # type: ignore[union-attr]
            total += len(batch_ids)

        elapsed_ms = (time.monotonic() - start) * 1000
        self._perf.record_add(elapsed_ms, len(ids))
        logger.debug("VectorStore upserted %d documents in %.0fms", len(ids), elapsed_ms)
        return len(ids)

    def query(self, query_text: str, top_k: int = 5, scope: str = "all") -> list[dict[str, Any]]:
        if not query_text:
            return []

        start = time.monotonic()
        self._ensure_collection()

        if not self._collection.count():
            return []
        top_k = max(1, top_k)
        lexical = self._mode == "lexical"
        query_terms = terms(query_text) if lexical else set()
        if lexical and not query_terms:
            return []
        result = self._collection.query(
            query_embeddings=self._embed([query_text]),
            n_results=max(32, 4 * top_k) if lexical else top_k,
            where={"category": scope} if scope != "all" else None,
        )

        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        items: list[dict[str, Any]] = []
        for idx, doc_id in enumerate(ids):
            doc = (documents[idx] if idx < len(documents) else "") or ""
            distance = distances[idx] if idx < len(distances) else None
            if not lexical and distance is not None:
                # Chroma defaults to squared L2; MiniLM output is unit-normalized.
                distance = distance / 2
            if lexical:
                # Reject hash collisions and re-rank by true query-term coverage.
                overlap = query_terms & terms(doc)
                if not overlap:
                    continue
                distance = 1 - len(overlap) / len(query_terms)
            items.append({
                "id": doc_id, "document": doc,
                "metadata": (metadatas[idx] if idx < len(metadatas) else {}) or {},
                "distance": distance,
            })
        if lexical:
            items.sort(key=lambda item: item["distance"])

        elapsed_ms = (time.monotonic() - start) * 1000
        self._perf.record_query(elapsed_ms)
        return items[:top_k]

    def delete(self, ids: Iterable[str]) -> int:
        ids_list = [i for i in ids if i]
        if not ids_list:
            return 0

        self._ensure_collection()
        self._collection.delete(ids=ids_list)  # type: ignore[union-attr]
        logger.debug("VectorStore deleted %d ids", len(ids_list))
        return len(ids_list)

    def index_record(self, record: Any) -> int:
        """The incremental and rebuild paths use the same fragment IDs."""
        return self.rebuild_from_records([record])

    def rebuild_from_records(
        self,
        records: Iterable[Any],
        text_builder: Any | None = None,
        *,
        replace_all: bool = False,
    ) -> int:
        """Replace affected fragments, or explicitly rebuild this whole collection."""
        prepared = []
        file_ids = set()
        for record in records:
            if text_builder is not None:
                row = text_builder(record)
                if row[0]:
                    prepared.append(row)
            else:
                for row in fragments(record):
                    prepared.append(row)
                    file_ids.add(row[2]["file_id"])
        if not prepared and not replace_all:
            return 0

        old_ids: set[str] = set()
        if replace_all:
            self._ensure_collection()
            old_ids.update(self._collection.get(include=[])["ids"])
        elif file_ids:
            self._ensure_collection()
            if self._collection.count():
                # Pre-fragment SmartLit used file_id itself as the row ID.
                old_ids.update(self._collection.get(ids=list(file_ids), include=[])["ids"])
                old_ids.update(self._collection.get(
                    where={"file_id": {"$in": list(file_ids)}}, include=[],
                )["ids"])
        ids = [row[0] for row in prepared]
        count = self.add_documents(
            ids=ids,
            documents=[row[1] for row in prepared],
            metadatas=[row[2] for row in prepared],
        )
        stale = sorted(old_ids.difference(ids))
        for start in range(0, len(stale), self._batch_size):
            self.delete(stale[start:start + self._batch_size])
        return count

    def reset(self) -> bool:
        """Only reset this collection; never remove a shared store directory."""
        try:
            self._ensure_collection()
            with self._lock:
                self._client.delete_collection(name=self._collection_name)
                self._collection = None
                self._perf = _PerfStats()
            return True
        except Exception:
            logger.warning("VectorStore reset failed", exc_info=True)
            return False
