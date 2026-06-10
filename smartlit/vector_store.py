"""Vector store abstraction for SmartLit using ChromaDB.

Provides a thin wrapper around ChromaDB persistent storage so the rest of the
system can manage semantic indexing without depending on Chroma-specific APIs.

Design goals
- Default to Chroma's built-in embedding function (all-MiniLM-L6-v2)
- Keep operations local-only and file-based by default
- Provide safe fallbacks when Chroma is not available
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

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

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "available": self.available,
            "path": self.path,
            "collection": self.collection,
            "count": self.count,
            "import_error": self.import_error,
        }



class _FallbackEmbeddingFunction:
    """Deterministic local fallback embedding for environments without model access."""

    def __call__(self, input):  # type: ignore[override]
        results = []
        for text in input or []:
            vector = [0.0] * 64
            for idx, char in enumerate(str(text)):
                vector[idx % 64] += (ord(char) % 97) / 97.0
            results.append(vector)
        return results


def _resolve_embedding_function():
    try:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        return DefaultEmbeddingFunction()
    except Exception:
        return _FallbackEmbeddingFunction()


class VectorStore:
    """Thin ChromaDB wrapper for literature indexing."""

    def __init__(
        self,
        store_path: str = "chroma_db",
        collection_name: str = "smartlit_literature",
    ) -> None:
        self._store_path = Path(store_path)
        self._collection_name = collection_name
        self._client: Any | None = None
        self._collection: Any | None = None

    # -- lifecycle -----------------------------------------------------------

    def _ensure_client(self) -> None:
        if not _CHROMA_AVAILABLE:
            raise ImportError(
                "ChromaDB is not available: %s" % (_CHROMA_IMPORT_ERROR or "unknown error")
            )
        if self._client is None:
            self._store_path.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(self._store_path),
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            logger.debug("ChromaDB client initialized at %s", self._store_path)

    def _ensure_collection(self) -> None:
        self._ensure_client()
        if self._collection is None:
            self._collection = self._client.get_or_create_collection(
                name=self._collection_name,
                embedding_function=_resolve_embedding_function(),
            )
            logger.debug(
                "ChromaDB collection ready: %s (count=%s)",
                self._collection_name,
                self._collection.count(),
            )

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
        )

    def add_documents(
        self,
        ids: Sequence[str],
        documents: Sequence[str],
        metadatas: Sequence[dict[str, Any]] | None = None,
    ) -> int:
        if not ids:
            return 0

        self._ensure_collection()

        safe_documents: list[str] = []
        for document in documents:
            if document is None:
                safe_documents.append("")
            elif not isinstance(document, str):
                safe_documents.append(str(document))
            else:
                safe_documents.append(document)

        payload: dict[str, Any] = {
            "ids": list(ids),
            "documents": safe_documents,
        }
        if metadatas is not None:
            payload["metadatas"] = list(metadatas)

        self._collection.upsert(**payload)  # type: ignore[union-attr]
        logger.debug("VectorStore upserted %d documents", len(ids))
        return len(ids)

    def query(self, query_text: str, top_k: int = 5) -> list[dict[str, Any]]:
        if not query_text:
            return []

        self._ensure_collection()

        result = self._collection.query(  # type: ignore[union-attr]
            query_texts=[query_text],
            n_results=max(1, top_k),
        )

        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        items: list[dict[str, Any]] = []
        for idx, doc_id in enumerate(ids):
            items.append(
                {
                    "id": doc_id,
                    "document": documents[idx] if idx < len(documents) else "",
                    "metadata": metadatas[idx] if idx < len(metadatas) else {},
                    "distance": distances[idx] if idx < len(distances) else None,
                }
            )
        return items

    def delete(self, ids: Iterable[str]) -> int:
        ids_list = [i for i in ids if i]
        if not ids_list:
            return 0

        self._ensure_collection()
        self._collection.delete(ids=ids_list)  # type: ignore[union-attr]
        logger.debug("VectorStore deleted %d ids", len(ids_list))
        return len(ids_list)

    def rebuild_from_records(
        self,
        records: Iterable[Any],
        text_builder: Any | None = None,
    ) -> int:
        """Rebuild the vector store from literature records.

        ``text_builder`` is an optional callable accepting a record and
        returning ``(id, document, metadata)``. When omitted the function uses
        a conservative default based on common ``LiteratureRecord`` fields.
        """

        prepared: list[tuple[str, str, dict[str, Any]]] = []
        for record in records:
            if text_builder is not None:
                file_id, document, metadata = text_builder(record)
            else:
                file_id = getattr(record, "file_id", None) or ""
                title = getattr(record, "title", None) or ""
                authors = getattr(record, "authors", None) or []
                year = getattr(record, "year", None) or ""
                doi = getattr(record, "doi", None) or ""
                category = getattr(record, "category", None) or ""
                tags = getattr(record, "research_tags", None) or []

                document = " ".join(
                    [
                        str(title),
                        ", ".join(str(a) for a in authors),
                        str(year),
                        str(doi),
                        str(category),
                        ", ".join(str(t) for t in tags),
                    ]
                ).strip()

                metadata = {
                    "title": title,
                    "year": year,
                    "doi": doi,
                    "category": category,
                    "source": "rebuild",
                }

            if not file_id:
                continue

            prepared.append((str(file_id), document or "", metadata))

        if not prepared:
            return 0

        return self.add_documents(
            ids=[item[0] for item in prepared],
            documents=[item[1] for item in prepared],
            metadatas=[item[2] for item in prepared],
        )

    def reset(self) -> bool:
        """Remove local vector store data when safe."""
        try:
            if self._store_path.exists():
                shutil.rmtree(self._store_path)
                logger.info("VectorStore reset removed %s", self._store_path)
            self._client = None
            self._collection = None
            return True
        except Exception:
            logger.warning("VectorStore reset failed", exc_info=True)
            return False
