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

    ABSTRACT = "abstract"
    FULL_TEXT = "full_text"
    CUSTOM = "custom"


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
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)