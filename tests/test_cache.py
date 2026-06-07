"""Tests for AI extraction cache (smartlit.cache) and cache integration in AIEngine."""

import pytest
from unittest.mock import patch, MagicMock

from smartlit.cache import AICache
from smartlit.ai_engine import AIEngine
from prompts.extraction_schemas import ExtractedKnowledge


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SAMPLE_RESULT: dict = {
    "title": "Deep Learning for Medical Imaging",
    "authors": ["Smith, J.", "Johnson, A."],
    "year": 2024,
    "doi": "10.1234/example",
    "abstract_zh": "深度学习医学影像",
    "key_findings": [
        {
            "statement": "CNN 达到 95% 准确率",
            "evidence": "Table 1",
            "citations": [1, 2],
        }
    ],
    "methodology": "CNN 架构训练",
    "limitations": ["样本量有限"],
    "keywords": ["深度学习", "医学影像", "CNN"],
    "relevance_score": 0.85,
}


@pytest.fixture
def cache(tmp_path):
    """Create a temporary AICache instance."""
    db_path = tmp_path / "test_cache.db"
    c = AICache(db_path=str(db_path))
    yield c
    c.close()


# ---------------------------------------------------------------------------
# AICache unit tests
# ---------------------------------------------------------------------------


class TestAICacheUnit:
    """Unit tests for AICache methods."""

    def test_get_miss_returns_none(self, cache: AICache):
        """Cache miss returns None."""
        result = cache.get("file-001", "gpt-4o-mini", "abc123", "abstract")
        assert result is None

    def test_put_then_get_returns_data(self, cache: AICache):
        """After put, get returns the stored dict."""
        cache.put("file-001", "gpt-4o-mini", "abc123", "abstract", SAMPLE_RESULT)
        result = cache.get("file-001", "gpt-4o-mini", "abc123", "abstract")
        assert result is not None
        assert result["title"] == SAMPLE_RESULT["title"]
        assert result["year"] == 2024
        assert len(result["key_findings"]) == 1

    def test_key_isolation_different_model(self, cache: AICache):
        """Different model produces a separate cache entry."""
        cache.put("file-001", "gpt-4o-mini", "abc123", "abstract", SAMPLE_RESULT)
        other = {**SAMPLE_RESULT, "title": "Other Model Result"}
        cache.put("file-001", "gpt-4o", "abc123", "abstract", other)

        r1 = cache.get("file-001", "gpt-4o-mini", "abc123", "abstract")
        r2 = cache.get("file-001", "gpt-4o", "abc123", "abstract")
        assert r1["title"] == "Deep Learning for Medical Imaging"
        assert r2["title"] == "Other Model Result"

    def test_key_isolation_different_granularity(self, cache: AICache):
        """Different granularity produces a separate cache entry."""
        cache.put("file-001", "gpt-4o-mini", "abc123", "abstract", SAMPLE_RESULT)
        other = {**SAMPLE_RESULT, "title": "Full Text Result"}
        cache.put("file-001", "gpt-4o-mini", "abc123", "full_text", other)

        r1 = cache.get("file-001", "gpt-4o-mini", "abc123", "abstract")
        r2 = cache.get("file-001", "gpt-4o-mini", "abc123", "full_text")
        assert r1["title"] == "Deep Learning for Medical Imaging"
        assert r2["title"] == "Full Text Result"

    def test_key_isolation_different_file(self, cache: AICache):
        """Different file_id produces a separate cache entry."""
        cache.put("file-001", "gpt-4o-mini", "abc123", "abstract", SAMPLE_RESULT)
        other = {**SAMPLE_RESULT, "title": "Another Paper"}
        cache.put("file-002", "gpt-4o-mini", "abc123", "abstract", other)

        r1 = cache.get("file-001", "gpt-4o-mini", "abc123", "abstract")
        r2 = cache.get("file-002", "gpt-4o-mini", "abc123", "abstract")
        assert r1["title"] == "Deep Learning for Medical Imaging"
        assert r2["title"] == "Another Paper"

    def test_overwrite_on_conflict(self, cache: AICache):
        """Putting the same key twice overwrites the previous value."""
        cache.put("file-001", "gpt-4o-mini", "abc123", "abstract", SAMPLE_RESULT)
        updated = {**SAMPLE_RESULT, "title": "Updated Title"}
        cache.put("file-001", "gpt-4o-mini", "abc123", "abstract", updated)

        result = cache.get("file-001", "gpt-4o-mini", "abc123", "abstract")
        assert result["title"] == "Updated Title"

    def test_stats_empty(self, cache: AICache):
        """Stats on empty cache returns zeros."""
        s = cache.stats()
        assert s["total_entries"] == 0
        assert s["by_model"] == {}
        assert s["total_bytes"] == 0

    def test_stats_after_inserts(self, cache: AICache):
        """Stats reflect inserted entries and per-model counts."""
        cache.put("f1", "gpt-4o-mini", "h1", "abstract", SAMPLE_RESULT)
        cache.put("f2", "gpt-4o-mini", "h1", "abstract", SAMPLE_RESULT)
        cache.put("f3", "gpt-4o", "h1", "abstract", SAMPLE_RESULT)

        s = cache.stats()
        assert s["total_entries"] == 3
        assert s["by_model"]["gpt-4o-mini"] == 2
        assert s["by_model"]["gpt-4o"] == 1
        assert s["total_bytes"] > 0


# ---------------------------------------------------------------------------
# AIEngine + cache integration tests
# ---------------------------------------------------------------------------



class TestAIEngineCacheIntegration:
    """Integration tests for AIEngine with AICache attached."""

    @pytest.fixture
    def engine_with_cache(self, tmp_path):
        """Create an AIEngine with an attached temp AICache."""
        db_path = tmp_path / "engine_cache.db"
        c = AICache(db_path=str(db_path))
        engine = AIEngine(model="gpt-4o-mini", cache=c)
        yield engine
        c.close()

    def test_cache_hit_skips_llm(self, engine_with_cache: AIEngine):
        """Second extract with same file_id skips LLM and returns cached result."""
        # First call: populate the cache via normal extract flow
        with patch.object(engine_with_cache, "_call_llm", return_value=SAMPLE_RESULT) as mock_llm:
            result1 = engine_with_cache.extract(
                content="whatever", granularity="abstract", file_id="file-001"
            )
            assert mock_llm.call_count == 1

        # Second call: should hit cache and skip LLM
        with patch.object(engine_with_cache, "_call_llm") as mock_llm2:
            result2 = engine_with_cache.extract(
                content="whatever", granularity="abstract", file_id="file-001"
            )
            mock_llm2.assert_not_called()

        assert isinstance(result2, ExtractedKnowledge)
        assert result2.title == "Deep Learning for Medical Imaging"

    def test_cache_miss_calls_llm_and_stores(self, engine_with_cache: AIEngine):
        """On miss, LLM is called and result is stored in cache."""
        assert engine_with_cache.cache.stats()["total_entries"] == 0

        with patch.object(engine_with_cache, "_call_llm", return_value=SAMPLE_RESULT) as mock_llm:
            result = engine_with_cache.extract(
                content="paper content", granularity="abstract", file_id="file-001"
            )
            mock_llm.assert_called_once()

        assert isinstance(result, ExtractedKnowledge)
        assert result.title == "Deep Learning for Medical Imaging"
        # Verify cache now has the entry via stats
        assert engine_with_cache.cache.stats()["total_entries"] == 1

    def test_no_file_id_skips_cache(self, engine_with_cache: AIEngine):
        """When file_id is None, cache is not consulted or written."""
        with patch.object(engine_with_cache, "_call_llm", return_value=SAMPLE_RESULT):
            result = engine_with_cache.extract(
                content="paper content", granularity="abstract", file_id=None
            )

        assert isinstance(result, ExtractedKnowledge)
        assert engine_with_cache.cache.stats()["total_entries"] == 0

    def test_no_cache_engine_behaves_normally(self, tmp_path):
        """Engine without cache works exactly as before."""
        engine = AIEngine(model="gpt-4o-mini")  # no cache
        assert engine.cache is None
        with patch.object(engine, "_call_llm", return_value=SAMPLE_RESULT):
            result = engine.extract(content="...", granularity="abstract", file_id="f1")
        assert isinstance(result, ExtractedKnowledge)

    def test_custom_prompt_changes_cache_key(self, engine_with_cache: AIEngine):
        """Different custom_prompt yields different prompt_hash, avoiding stale hits."""
        default_hash = AIEngine.get_prompt_hash(engine_with_cache.system_prompt)
        custom_hash = AIEngine.get_prompt_hash("custom extraction prompt")
        assert default_hash != custom_hash

        # Store under default prompt hash
        engine_with_cache.cache.put("file-001", "gpt-4o-mini", default_hash, "abstract", SAMPLE_RESULT)

        # Different custom prompt => different hash => cache miss
        with patch.object(engine_with_cache, "_call_llm", return_value=SAMPLE_RESULT) as mock_llm:
            engine_with_cache.extract(
                content="...", granularity="abstract",
                custom_prompt="custom extraction prompt", file_id="file-001"
            )
            mock_llm.assert_called_once()

    def test_granularity_isolation(self, engine_with_cache: AIEngine):
        """Cache distinguishes between abstract and full_text granularities."""
        with patch.object(engine_with_cache, "_call_llm", return_value=SAMPLE_RESULT):
            r1 = engine_with_cache.extract(
                content="...", granularity="abstract", file_id="file-001"
            )

        full_text_result = {**SAMPLE_RESULT, "title": "Full Text Extraction"}
        with patch.object(engine_with_cache, "_call_llm", return_value=full_text_result):
            r2 = engine_with_cache.extract(
                content="...", granularity="full_text", file_id="file-001"
            )

        assert r1.title == "Deep Learning for Medical Imaging"
        assert r2.title == "Full Text Extraction"
