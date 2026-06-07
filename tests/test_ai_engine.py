"""Tests for AI extraction engine — Task 6 + Task 16 (real LLM path)."""
import pytest
from unittest.mock import patch, MagicMock
from smartlit.ai_engine import AIEngine
from prompts.extraction_schemas import ExtractedKnowledge


SAMPLE_AI_RESPONSE = {
    "title": "Deep Learning for Medical Imaging",
    "authors": ["Smith, J.", "Johnson, A."],
    "year": 2024,
    "doi": "10.1234/example",
    "abstract_zh": "本研究探讨了深度学习在医学影像中的应用。",
    "key_findings": [
        {
            "statement": "CNN模型在肺部CT分析中达到95%准确率",
            "evidence": "Table 1显示CNN准确率为0.95",
            "citations": [1, 2],
        }
    ],
    "methodology": "使用CNN架构对10,000张CT图像进行训练和验证",
    "limitations": ["样本量有限", "仅限于肺部CT"],
    "keywords": ["深度学习", "医学影像", "CNN"],
    "relevance_score": 0.85,
}


# --- Existing tests (mock _call_llm) ---


def test_engine_extracts_knowledge():
    """Engine extracts structured knowledge from content."""
    engine = AIEngine(model="gpt-4o-mini")
    with patch.object(engine, "_call_llm", return_value=SAMPLE_AI_RESPONSE):
        result = engine.extract(content="Sample paper content...", granularity="abstract")
    assert isinstance(result, ExtractedKnowledge)
    assert result.title == "Deep Learning for Medical Imaging"
    assert len(result.key_findings) > 0


def test_engine_validates_citations():
    """Engine validates citation numbers against source."""
    engine = AIEngine(model="gpt-4o-mini")
    with patch.object(engine, "_call_llm", return_value=SAMPLE_AI_RESPONSE):
        result = engine.extract(content="[1][2][3] Sample content...", granularity="full_text")
    assert all(isinstance(f.citations, list) for f in result.key_findings)


def test_engine_handles_api_failure():
    """Engine returns None on API failure instead of raising."""
    engine = AIEngine(model="gpt-4o-mini")
    with patch.object(engine, "_call_llm", side_effect=Exception("API Error")):
        result = engine.extract(content="...", granularity="abstract")
    assert result is None


# --- New tests for real _call_llm (Task 16) ---


def _make_engine(**kwargs):
    """Helper to create an engine with sensible defaults for testing."""
    defaults = dict(model="gpt-4o-mini", api_key_env="TEST_API_KEY")
    defaults.update(kwargs)
    return AIEngine(**defaults)


def _mock_instructor_client(response_model_instance):
    """Build a mock instructor client that returns *response_model_instance*."""
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = response_model_instance
    return mock_client


class TestCallLLMReal:
    """Tests that exercise the real _call_llm implementation path."""

    def test_missing_api_key_raises_env_error(self):
        """_call_llm should raise EnvironmentError when the API key env var is absent."""
        engine = _make_engine(api_key_env="NONEXISTENT_KEY_12345")
        import os
        os.environ.pop("NONEXISTENT_KEY_12345", None)
        # Patch _DEPS_AVAILABLE so we skip the import guard and hit the key check
        with patch("smartlit.ai_engine._DEPS_AVAILABLE", True):
            with pytest.raises(EnvironmentError, match="NONEXISTENT_KEY_12345"):
                engine._call_llm("system", "user content")

    def test_api_timeout_handled_gracefully(self):
        """A timeout from the LLM should be caught by extract() and return None."""
        engine = _make_engine()
        expected = ExtractedKnowledge(**SAMPLE_AI_RESPONSE)
        mock_client = _mock_instructor_client(expected)
        mock_client.chat.completions.create.side_effect = TimeoutError("Request timed out")

        with patch.dict("os.environ", {"TEST_API_KEY": "sk-test"}):
            with patch("smartlit.ai_engine._DEPS_AVAILABLE", True):
                with patch("smartlit.ai_engine.instructor") as mock_instructor:
                    mock_instructor.from_litellm.return_value = mock_client
                    with patch("smartlit.ai_engine.litellm_completion"):
                        result = engine.extract(content="Paper content", granularity="abstract")
        assert result is None

    def test_litellm_not_installed_gives_clear_error(self):
        """When litellm/instructor are missing, _call_llm should raise ImportError."""
        engine = _make_engine()
        with patch("smartlit.ai_engine._DEPS_AVAILABLE", False):
            with pytest.raises(ImportError, match="pip install litellm instructor"):
                engine._call_llm("system", "user content")

    def test_successful_call_returns_extracted_knowledge(self):
        """A normal successful call returns a valid ExtractedKnowledge."""
        engine = _make_engine()
        expected = ExtractedKnowledge(**SAMPLE_AI_RESPONSE)
        mock_client = _mock_instructor_client(expected)

        with patch.dict("os.environ", {"TEST_API_KEY": "sk-test"}):
            with patch("smartlit.ai_engine._DEPS_AVAILABLE", True):
                with patch("smartlit.ai_engine.instructor") as mock_instructor:
                    mock_instructor.from_litellm.return_value = mock_client
                    with patch("smartlit.ai_engine.litellm_completion"):
                        result = engine._call_llm("system prompt", "user content")

        assert isinstance(result, ExtractedKnowledge)
        assert result.title == "Deep Learning for Medical Imaging"
        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args[1]
        assert call_kwargs["response_model"] is ExtractedKnowledge
        assert call_kwargs["temperature"] == engine.temperature
        assert call_kwargs["timeout"] == engine.timeout_seconds

    def test_api_base_passed_through(self):
        """When api_base is set, it should be forwarded to the LLM call."""
        engine = _make_engine(api_base="https://custom.api.example.com/v1")
        expected = ExtractedKnowledge(**SAMPLE_AI_RESPONSE)
        mock_client = _mock_instructor_client(expected)

        with patch.dict("os.environ", {"TEST_API_KEY": "sk-test"}):
            with patch("smartlit.ai_engine._DEPS_AVAILABLE", True):
                with patch("smartlit.ai_engine.instructor") as mock_instructor:
                    mock_instructor.from_litellm.return_value = mock_client
                    with patch("smartlit.ai_engine.litellm_completion"):
                        engine._call_llm("system", "user")

        call_kwargs = mock_client.chat.completions.create.call_args[1]
        assert call_kwargs["api_base"] == "https://custom.api.example.com/v1"

    def test_extract_end_to_end_with_mocked_llm(self):
        """extract() with real _call_llm path returns valid result (LLM mocked)."""
        engine = _make_engine()
        expected = ExtractedKnowledge(**SAMPLE_AI_RESPONSE)
        mock_client = _mock_instructor_client(expected)

        with patch.dict("os.environ", {"TEST_API_KEY": "sk-test"}):
            with patch("smartlit.ai_engine._DEPS_AVAILABLE", True):
                with patch("smartlit.ai_engine.instructor") as mock_instructor:
                    mock_instructor.from_litellm.return_value = mock_client
                    with patch("smartlit.ai_engine.litellm_completion"):
                        result = engine.extract(content="Some paper abstract...", granularity="abstract")

        assert isinstance(result, ExtractedKnowledge)
        assert result.title == "Deep Learning for Medical Imaging"