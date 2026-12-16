"""Separate the existence of a citation from factual verification."""

from __future__ import annotations

import re


def citation_check(text: str, count: int, *, enabled: bool = True) -> dict:
    if not enabled:
        return {"status": "not_run", "indices": [], "invalid_indices": []}
    markers = re.findall(r"\[([0-9]+)\]", text)
    # Extremely long numeric strings are invalid markers; do not parse unbounded integers.
    numbers = sorted({int(value) for value in markers if len(value) <= 9})
    invalid = [value for value in numbers if not 1 <= value <= count]
    invalid.extend(m[:24] + "…" for m in markers if len(m) > 9)
    return {
        "status": "invalid" if invalid else "valid" if numbers else "missing",
        "indices": [value for value in numbers if 1 <= value <= count],
        "invalid_indices": invalid,
    }


def match_evidence(
    review: object, snippets: dict[int, str], referenced: list[int]
) -> list[dict]:
    """Accept only exact quoted text from each cited source, not a model's claim alone."""
    if not isinstance(review, list) or not referenced:
        return []
    matched: dict[int, str] = {}

    def normalize(text: str) -> str:
        return " ".join(text.split())

    for row in review:
        if not isinstance(row, dict):
            continue
        source = row.get("source")
        quote = row.get("quote")
        if type(source) is int and source in referenced and isinstance(quote, str):
            quote = normalize(quote)
            if len(quote) >= 12 and quote in normalize(snippets.get(source) or ""):
                matched[source] = quote
    if matched.keys() != set(referenced):
        return []
    return [{"source": source, "quote": matched[source]} for source in referenced]
