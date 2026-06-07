"""Tests for Task 24: PromptManager deep integration into AIEngine."""
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.ai_engine import AIEngine, detect_discipline
from smartlit.prompt_manager import PromptManager
from prompts.extraction_schemas import ExtractedKnowledge


SAMPLE_AI_RESPONSE = {
    "title": "Test Paper",
    "authors": ["Author A"],
    "year": 2024,
    "doi": "10.1234/test",
    "abstract_zh": "Test abstract",
    "key_findings": [],
    "methodology": "Test method",
    "limitations": [],
    "keywords": ["test"],
    "relevance_score": 0.5,
}


# --- detect_discipline tests ---

class TestDetectDiscipline:
    """Test auto-detection of academic discipline."""

    def test_detect_medical_from_filename(self):
        assert detect_discipline(file_path="clinical_trial_results.pdf") == "medical"

    def test_detect_medical_from_title(self):
        assert detect_discipline(title="A Clinical Study on Drug Efficacy") == "medical"

    def test_detect_medical_chinese(self):
        assert detect_discipline(title="临床药物治疗研究") == "medical"

    def test_detect_economics_from_path(self):
        assert detect_discipline(file_path="/papers/economics/market_analysis.pdf") == "economics"

    def test_detect_economics_chinese(self):
        assert detect_discipline(title="金融市场波动分析") == "economics"

    def test_detect_law(self):
        assert detect_discipline(title="Judicial Review in Constitutional Law") == "law"

    def test_detect_engineering(self):
        assert detect_discipline(file_path="computer_vision_software.pdf") == "engineering"

    def test_detect_science(self):
        assert detect_discipline(title="Quantum Physics Experiments") == "science"

    def test_detect_history(self):
        assert detect_discipline(title="Archaeological Discoveries in Ancient History") == "history"

    def test_detect_art(self):
        assert detect_discipline(title="Modern Art and Design Trends") == "art"

    def test_detect_management(self):
        assert detect_discipline(title="Business Organization Leadership") == "management"

    def test_detect_agriculture(self):
        assert detect_discipline(title="Crop Yield and Soil Analysis") == "agriculture"

    def test_detect_military(self):
        assert detect_discipline(title="Military Defense Strategy") == "military"

    def test_detect_education(self):
        assert detect_discipline(title="Pedagogy and Teaching Curriculum") == "education"

    def test_detect_literature(self):
        assert detect_discipline(title="Poetry and Fiction in Modern Literature") == "literature"

    def test_detect_philosophy(self):
        assert detect_discipline(title="Ethics and Metaphysics in Philosophy") == "philosophy"

    def test_no_match_returns_none(self):
        assert detect_discipline(title="Random Stuff 12345") is None

    def test_empty_inputs_returns_none(self):
        assert detect_discipline() is None

    def test_metadata_used_for_detection(self):
        assert detect_discipline(metadata={"subject": "clinical medicine"}) == "medical"

    def test_first_match_wins(self):
        # "engineering" has "computer" which also doesn't overlap with others
        result = detect_discipline(title="Computer Software Engineering")
        assert result == "engineering"


# --- AIEngine PromptManager integration tests ---

@pytest.fixture
def template_dir(tmp_path):
    """Create a temporary template directory."""
    tdir = tmp_path / "templates"
    tdir.mkdir()
    (tdir / "default.yaml").write_text(
        "name: default\n"
        "description: Default template\n"
        "system_prompt: 'You are a default analyst.'\n"
        "user_prompt_template: 'Title={title} Authors={authors} Year={year} Content={content}'\n",
        encoding="utf-8",
    )
    (tdir / "medical.yaml").write_text(
        "name: medical\n"
        "description: Medical template\n"
        "system_prompt: 'You are a medical expert.'\n"
        "user_prompt_template: 'Medical: {title} by {authors} ({year}) {content}'\n",
        encoding="utf-8",
    )
    return tdir


class TestAIEngineTemplateIntegration:
    """Test AIEngine using PromptManager for prompt resolution."""

    def test_engine_uses_prompt_manager(self, template_dir):
        """Engine should use PromptManager to get prompts."""
        pm = PromptManager(template_dir=template_dir)
        engine = AIEngine(prompt_manager=pm, default_template="default")
        assert engine.prompt_manager is pm

    def test_resolve_template_returns_default_when_no_match(self, template_dir):
        """When no discipline detected, should return default_template."""
        pm = PromptManager(template_dir=template_dir)
        engine = AIEngine(prompt_manager=pm, default_template="default")
        result = engine._resolve_template(file_path="random.pdf", title="Random Paper")
        assert result == "default"

    def test_resolve_template_auto_detects_medical(self, template_dir):
        """Should auto-detect medical discipline."""
        pm = PromptManager(template_dir=template_dir)
        engine = AIEngine(prompt_manager=pm, default_template="default")
        result = engine._resolve_template(
            file_path="clinical_study.pdf",
            title="Clinical Trial Results"
        )
        assert result == "medical"

    def test_resolve_template_falls_back_when_template_missing(self, template_dir):
        """If detected discipline template doesn't exist, fall back to default."""
        pm = PromptManager(template_dir=template_dir)
        engine = AIEngine(prompt_manager=pm, default_template="default")
        # "philosophy" is detected but no philosophy.yaml exists
        result = engine._resolve_template(title="Ethics in Philosophy")
        assert result == "default"

    def test_extract_uses_template_system_prompt(self, template_dir):
        """extract() should use the template's system_prompt."""
        pm = PromptManager(template_dir=template_dir)
        engine = AIEngine(prompt_manager=pm, default_template="default")
        expected = ExtractedKnowledge(**SAMPLE_AI_RESPONSE)
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = expected

        with patch("smartlit.ai_engine._DEPS_AVAILABLE", True):
            with patch("smartlit.ai_engine.instructor") as mock_instructor:
                mock_instructor.from_litellm.return_value = mock_client
                with patch("smartlit.ai_engine.litellm_completion"):
                    with patch.dict("os.environ", {"OPENAI_API_KEY": "sk-test"}):
                        engine.extract(
                            content="Paper content here",
                            granularity="abstract",
                            file_path="clinical_study.pdf",
                            title="Clinical Trial on Drug X",
                        )

        call_kwargs = mock_client.chat.completions.create.call_args[1]
        system_msg = call_kwargs["messages"][0]["content"]
        assert "medical expert" in system_msg

    def test_extract_renders_user_prompt_with_metadata(self, template_dir):
        """extract() should render user prompt with title/authors/year/content."""
        pm = PromptManager(template_dir=template_dir)
        engine = AIEngine(prompt_manager=pm, default_template="default")
        expected = ExtractedKnowledge(**SAMPLE_AI_RESPONSE)
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = expected

        with patch("smartlit.ai_engine._DEPS_AVAILABLE", True):
            with patch("smartlit.ai_engine.instructor") as mock_instructor:
                mock_instructor.from_litellm.return_value = mock_client
                with patch("smartlit.ai_engine.litellm_completion"):
                    with patch.dict("os.environ", {"OPENAI_API_KEY": "sk-test"}):
                        engine.extract(
                            content="Paper content here",
                            granularity="abstract",
                            title="My Test Paper",
                            authors=["Smith, J."],
                            year=2024,
                        )

        call_kwargs = mock_client.chat.completions.create.call_args[1]
        user_msg = call_kwargs["messages"][1]["content"]
        assert "My Test Paper" in user_msg
        assert "Smith, J." in user_msg
        assert "2024" in user_msg

    def test_extract_custom_prompt_bypasses_prompt_manager(self, template_dir):
        """When custom_prompt is given, PromptManager should be bypassed."""
        pm = PromptManager(template_dir=template_dir)
        engine = AIEngine(prompt_manager=pm, default_template="default")
        expected = ExtractedKnowledge(**SAMPLE_AI_RESPONSE)
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = expected

        with patch("smartlit.ai_engine._DEPS_AVAILABLE", True):
            with patch("smartlit.ai_engine.instructor") as mock_instructor:
                mock_instructor.from_litellm.return_value = mock_client
                with patch("smartlit.ai_engine.litellm_completion"):
                    with patch.dict("os.environ", {"OPENAI_API_KEY": "sk-test"}):
                        engine.extract(
                            content="Content",
                            granularity="abstract",
                            custom_prompt="Custom system prompt here",
                        )

        call_kwargs = mock_client.chat.completions.create.call_args[1]
        system_msg = call_kwargs["messages"][0]["content"]
        assert system_msg == "Custom system prompt here"

    def test_engine_creates_default_prompt_manager(self):
        """When no PromptManager provided, engine creates one from prompts/ dir."""
        engine = AIEngine()
        assert isinstance(engine.prompt_manager, PromptManager)

    def test_config_default_template_used(self, template_dir):
        """AIConfig.default_template should be respected."""
        pm = PromptManager(template_dir=template_dir)
        engine = AIEngine(prompt_manager=pm, default_template="medical")
        result = engine._resolve_template(title="Random Unknown Topic")
        assert result == "medical"
