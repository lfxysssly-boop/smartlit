"""Data models for SmartLit."""

from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class ProcessingStatus(str, Enum):
    """Processing status for a literature record."""

    PENDING = "pending"
    SCANNING = "scanning"
    PARSING = "parsing"
    EXTRACTING = "extracting"
    SAVING = "saving"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class Granularity(str, Enum):
    """Extraction granularity levels."""

    MINIMAL = "minimal"
    FULL_TEXT = "full_text"
    STANDARD = "standard"


class LiteratureRecord(BaseModel):
    """A single literature record."""

    file_id: str
    original_path: Path
    file_hash: str
    title: Optional[str] = None
    authors: list[str] = Field(default_factory=list)
    year: Optional[int] = None
    doi: Optional[str] = None
    status: ProcessingStatus = ProcessingStatus.PENDING
    mineru_output_path: Optional[Path] = None
    ai_output_path: Optional[Path] = None
    obsidian_note_path: Optional[Path] = None
    # Phase 4: Classification and sync fields
    category: Optional[str] = None
    classification_confidence: Optional[float] = None
    classification_method: Optional[str] = None
    last_stage: Optional[str] = None
    # Phase 1: Quality assessment fields
    quality_score: Optional[int] = None
    quality_issues: list[str] = Field(default_factory=list)
    needs_review: bool = False
    # Phase 3 T3.1: Multi-dimensional classification fields
    research_tags: list[str] = Field(default_factory=list)       # 研究方向标签（多标签）
    archive_folder: Optional[str] = None                         # 用户归档路径
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
