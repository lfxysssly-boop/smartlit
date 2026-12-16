"""Offline lexical retrieval and source-preserving extraction from parser output."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any


def terms(text: str) -> set[str]:
    """Word tokens and overlapping Han bigrams, never a semantic model."""
    tokens: set[str] = set()
    for token in re.findall(r"[\u3400-\u9fff]+|[^\W_\u3400-\u9fff]+", text.casefold()):
        if len(token) > 1 and "\u3400" <= token[0] <= "\u9fff":
            tokens.update(token[i : i + 2] for i in range(len(token) - 1))
        else:
            tokens.add(token)
    return tokens


def lexical_vector(text: str) -> list[float]:
    """Normalized hashed term presence for Chroma candidate retrieval only."""
    vector = [0.0] * 2048
    for token in terms(text):
        digest = hashlib.blake2s(token.encode(), digest_size=2).digest()
        vector[int.from_bytes(digest, "big") % len(vector)] = 1.0
    norm = math.sqrt(sum(vector)) or 1
    return [v / norm for v in vector]


def _chunks(text: str) -> Iterator[str]:
    # Keep each fragment within one physical page and show its full text to users.
    text = text.strip()
    while text:
        yield text[:500]
        if len(text) <= 500:
            break
        text = text[430:]


def _read_parse(record: Any) -> dict[str, Any]:
    path = getattr(record, "mineru_output_path", None)
    if not path or Path(path).suffix.lower() != ".json":
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def fragments(record: Any) -> Iterator[tuple[str, str, dict[str, Any]]]:
    """Prefer evidence with physical pages, then unpaged text, then metadata."""
    file_id = str(getattr(record, "file_id", None) or "")
    if not file_id:
        return
    data = _read_parse(record)
    info = data.get("metadata")
    pages = info.get("pages") if isinstance(info, dict) else None
    if type(pages) is not int or pages < 0:
        pages = 0
    meta = {
        k: getattr(record, k, None) or "" for k in ("title", "year", "doi", "category")
    }
    meta.update(file_id=file_id, pages=pages)
    rows = data.get("page_texts")
    indexed = set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        page, text = row.get("page"), row.get("text")
        if (
            type(page) is not int
            or page < 1
            or page in indexed
            or (pages and page > pages)
        ):
            continue
        if not isinstance(text, str) or not text.strip():
            continue
        indexed.add(page)
        for i, chunk in enumerate(_chunks(text)):
            yield f"{file_id}:p{page}:{i}", chunk, dict(meta, kind="page", page=page)
    if indexed:
        return
    content = data.get("content")
    if isinstance(content, str) and content.strip():
        for i, chunk in enumerate(_chunks(content)):
            yield f"{file_id}:text:{i}", chunk, dict(meta, kind="text")
        return
    authors = getattr(record, "authors", None) or []
    tags = getattr(record, "research_tags", None) or []
    fields = [
        meta["title"],
        *authors,
        meta["year"],
        meta["doi"],
        meta["category"],
        *tags,
    ]
    yield file_id, " ".join(str(x) for x in fields if x), dict(meta, kind="metadata")
