"""Pydantic schemas for structured knowledge extraction from academic papers."""
from __future__ import annotations
from pydantic import BaseModel, Field


class KeyFinding(BaseModel):
    """A single key finding extracted from a paper."""
    statement: str = Field(description="核心发现/结论")
    evidence: str = Field(description="支持证据")
    citations: list[int] = Field(default_factory=list, description="对应的参考文献编号")


class ExtractedKnowledge(BaseModel):
    """Structured knowledge extracted from an academic paper."""
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    abstract_zh: str = ""
    key_findings: list[KeyFinding] = Field(default_factory=list)
    methodology: str = ""
    limitations: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    relevance_score: float = Field(default=0.0, ge=0.0, le=1.0)
