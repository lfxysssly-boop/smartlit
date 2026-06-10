"""Tests for Phase 3 T3.1: Classification module refactoring.

Tests multi-dimensional classification: discipline + research tags + archive rules.
"""
import json
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

from smartlit.classifier import ClassificationResult, DocumentClassifier
from smartlit.config import ClassifierConfig
from smartlit.db import Database
from smartlit.models import LiteratureRecord, ProcessingStatus


# --- ClassificationResult tests ---

class TestClassificationResult:
    def test_has_research_tags_field(self):
        cr = ClassificationResult(category="science", confidence=0.9, method="llm")
        assert cr.research_tags == []
        assert isinstance(cr.research_tags, list)

    def test_has_archive_folder_field(self):
        cr = ClassificationResult(category="science", confidence=0.9, method="llm")
        assert cr.archive_folder == ""

    def test_research_tags_in_to_dict(self):
        cr = ClassificationResult(
            category="science", confidence=0.9, method="llm",
            research_tags=["machine learning", "NLP"],
        )
        d = cr.to_dict()
        assert "research_tags" in d
        assert d["research_tags"] == ["machine learning", "NLP"]

    def test_archive_folder_in_to_dict(self):
        cr = ClassificationResult(
            category="science", confidence=0.9, method="llm",
            archive_folder="AI/ML",
        )
        d = cr.to_dict()
        assert "archive_folder" in d
        assert d["archive_folder"] == "AI/ML"


# --- ClassifierConfig tests ---

class TestClassifierConfig:
    def test_max_research_tags_default(self):
        cfg = ClassifierConfig()
        assert cfg.max_research_tags == 5

    def test_archive_rules_default_empty(self):
        cfg = ClassifierConfig()
        assert cfg.archive_rules == []

    def test_default_archive_folder(self):
        cfg = ClassifierConfig()
        assert cfg.default_archive_folder == "未分类"

    def test_custom_archive_rules(self):
        cfg = ClassifierConfig(
            archive_rules=[{"pattern": "deep learning", "folder": "AI/深度学习"}]
        )
        assert len(cfg.archive_rules) == 1
        assert cfg.archive_rules[0]["pattern"] == "deep learning"


# --- DocumentClassifier method tests ---

class TestDocumentClassifierMethods:
    def test_classify_with_tags_returns_result(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        result = dc.classify_with_tags(title="A study on economics", keywords=["finance", "market"])
        assert isinstance(result, ClassificationResult)
        assert result.category in ClassifierConfig().categories

    def test_classify_with_tags_extracts_tags_from_keywords(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        result = dc.classify_with_tags(
            title="Test", keywords=["machine learning", "deep learning", "NLP"],
        )
        assert len(result.research_tags) > 0
        assert "machine learning" in result.research_tags

    def test_classify_with_tags_limits_tags(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False, max_research_tags=2))
        result = dc.classify_with_tags(
            title="Test", keywords=["a", "b", "c", "d", "e"],
        )
        assert len(result.research_tags) <= 2

    def test_apply_archive_rules_matching(self):
        cfg = ClassifierConfig(
            archive_rules=[
                {"pattern": "economics", "folder": "经济学"},
                {"pattern": "machine learning", "folder": "AI/ML"},
            ]
        )
        dc = DocumentClassifier(config=cfg)
        folder = dc._apply_archive_rules(
            title="Economics of trade", keywords=["trade", "market"],
        )
        assert folder == "经济学"

    def test_apply_archive_rules_no_match(self):
        cfg = ClassifierConfig(
            archive_rules=[{"pattern": "economics", "folder": "经济学"}],
            default_archive_folder="未分类",
        )
        dc = DocumentClassifier(config=cfg)
        folder = dc._apply_archive_rules(
            title="Physics study", keywords=["quantum"],
        )
        assert folder == "未分类"

    def test_batch_classify_skips_already_classified(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        record = LiteratureRecord(
            file_id="test1", original_path=Path("test.pdf"), file_hash="abc",
            category="science", classification_confidence=0.9,
        )
        results = dc.batch_classify([record])
        assert len(results) == 1
        assert results[0].method == "skipped"

    def test_batch_classify_classifies_unclassified(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        record = LiteratureRecord(
            file_id="test2", original_path=Path("test.pdf"), file_hash="def",
            title="Introduction to Law", authors=["Author"],
        )
        results = dc.batch_classify([record])
        assert len(results) == 1
        assert results[0].category != ""

    def test_batch_classify_force_reclassifies(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        record = LiteratureRecord(
            file_id="test3", original_path=Path("test.pdf"), file_hash="ghi",
            title="Legal Studies", category="other",
        )
        results = dc.batch_classify([record], force=True)
        assert len(results) == 1
        assert results[0].method != "skipped"

    def test_batch_classify_progress_callback(self):
        dc = DocumentClassifier(config=ClassifierConfig(use_llm=False))
        records = [
            LiteratureRecord(file_id=f"r{i}", original_path=Path(f"t{i}.pdf"), file_hash=f"h{i}")
            for i in range(3)
        ]
        progress = []
        dc.batch_classify(records, progress_callback=lambda c, t: progress.append((c, t)))
        assert len(progress) == 3
        assert progress[-1][0] == 3


# --- Database integration tests ---

class TestDatabasePhase3:
    def test_research_tags_column_exists(self):
        db = Database(":memory:")
        cursor = db._conn.execute("PRAGMA table_info(records)")
        columns = [row[1] for row in cursor.fetchall()]
        assert "research_tags" in columns
        db.close()

    def test_archive_folder_column_exists(self):
        db = Database(":memory:")
        cursor = db._conn.execute("PRAGMA table_info(records)")
        columns = [row[1] for row in cursor.fetchall()]
        assert "archive_folder" in columns
        db.close()

    def test_upsert_and_retrieve_research_tags(self):
        db = Database(":memory:")
        record = LiteratureRecord(
            file_id="tag1", original_path=Path("test.pdf"), file_hash="hash_tag1",
            research_tags=["NLP", "machine learning"],
            archive_folder="AI/ML",
        )
        db.upsert_record(record)
        retrieved = db.get_record("tag1")
        assert retrieved is not None
        assert retrieved.research_tags == ["NLP", "machine learning"]
        assert retrieved.archive_folder == "AI/ML"
        db.close()


# --- LiteratureRecord model tests ---

class TestLiteratureRecordPhase3:
    def test_research_tags_default(self):
        r = LiteratureRecord(file_id="x", original_path=Path("a.pdf"), file_hash="h")
        assert r.research_tags == []

    def test_archive_folder_default(self):
        r = LiteratureRecord(file_id="x", original_path=Path("a.pdf"), file_hash="h")
        assert r.archive_folder is None
