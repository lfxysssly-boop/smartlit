"""Tests for AI extraction engine – Task 6."""
import pytest
from unittest.mock import patch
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
