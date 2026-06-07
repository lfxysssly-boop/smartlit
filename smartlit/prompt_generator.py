"""Intelligent prompt generation for SmartLit (Phase 4 T4.3).

LLM-generated discipline-specific prompt templates, YAML persistence,
quality validation, and version management.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import yaml

from smartlit.prompt_manager import PromptManager
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.prompt_generator")

# Optional runtime dependencies
try:
    import instructor
    from litellm import completion as litellm_completion

    _DEPS_AVAILABLE = True
except ImportError:
    instructor = None
    litellm_completion = None
    _DEPS_AVAILABLE = False


_GENERATE_SYSTEM_PROMPT = """You are an expert academic prompt engineer. Given a discipline name and optional sample paper metadata, generate an extraction prompt template for academic literature analysis.

Your output must be valid JSON with these fields:
- "system_prompt": A system message that sets up the AI as a domain expert for this discipline
- "user_prompt_template": A user message template using {title}, {authors}, {year}, {content} placeholders
- "description": A brief description of this template (1-2 sentences)
- "extraction_focus": A list of key aspects to extract for this discipline

Make the system_prompt specific to the discipline's methodology, terminology, and typical research patterns.
Make the user_prompt_template ask for discipline-relevant extraction (e.g., clinical trials for medicine, legal precedents for law).
"""

_IMPROVE_SYSTEM_PROMPT = """You are an expert academic prompt engineer. Given an existing prompt template and quality feedback, improve the template.

Respond with JSON: {{"system_prompt": "...", "user_prompt_template": "...", "improvements": ["list of changes made"]}}
"""


class PromptGenerator:
    """Generate and manage discipline-specific prompt templates using LLM.

    Features:
    - Generate new templates for unknown disciplines
    - Improve existing templates based on extraction quality feedback
    - Validate template format and completeness
    - YAML persistence with version tracking
    """

    def __init__(
        self,
        prompt_manager: PromptManager | None = None,
        template_dir: str | Path = "prompts/templates",
        model: str = "gpt-4o-mini",
        api_base: str | None = None,
        api_key_env: str = "OPENAI_API_KEY",
        temperature: float = 0.3,
    ) -> None:
        self.prompt_manager = prompt_manager or PromptManager(template_dir=template_dir)
        self.template_dir = Path(template_dir)
        self.model = model
        self.api_base = api_base
        self.api_key_env = api_key_env
        self.temperature = temperature

    def generate_for_discipline(
        self,
        discipline: str,
        sample_papers: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any] | None:
        """Generate a new prompt template for a discipline.

        Args:
            discipline: Discipline name (e.g., "psychology", "sociology")
            sample_papers: Optional list of sample paper metadata dicts

        Returns:
            Generated template dict with system_prompt, user_prompt_template, description,
            or None if generation failed
        """
        # Check if template already exists
        existing = self.prompt_manager.list_templates()
        existing_names = {t["name"] for t in existing}
        if discipline in existing_names:
            logger.info("Template for '%s' already exists, skipping generation", discipline)
            return self.prompt_manager.get_template(discipline)

        template = self._generate_via_llm(discipline, sample_papers)
        if template is None:
            logger.warning("Failed to generate template for '%s'", discipline)
            return None

        # Add metadata
        template["name"] = discipline
        template["version"] = 1
        template["auto_generated"] = True

        # Validate
        if not self.validate_template(template):
            logger.warning("Generated template for '%s' failed validation", discipline)
            return None

        # Save to YAML
        self._save_template(discipline, template)
        logger.info("Generated and saved template for '%s'", discipline)
        return template

    def improve_template(
        self,
        discipline: str,
        quality_feedback: str,
    ) -> dict[str, Any] | None:
        """Improve an existing template based on quality feedback.

        Args:
            discipline: Discipline name
            quality_feedback: Description of issues or improvements needed

        Returns:
            Improved template dict or None if improvement failed
        """
        current = self.prompt_manager.get_template(discipline)
        if current is None:
            logger.warning("No template found for '%s' to improve", discipline)
            return None

        improved = self._improve_via_llm(current, quality_feedback)
        if improved is None:
            logger.warning("Failed to improve template for '%s'", discipline)
            return None

        # Increment version
        current_version = current.get("version", 0)
        improved["version"] = current_version + 1
        improved["name"] = discipline

        if not self.validate_template(improved):
            logger.warning("Improved template for '%s' failed validation", discipline)
            return None

        self._save_template(discipline, improved)
        logger.info("Improved template for '%s' (v%d -> v%d)", discipline, current_version, improved["version"])
        return improved

    def validate_template(self, template: dict[str, Any]) -> bool:
        """Validate a template has required fields and correct format.

        Args:
            template: Template dict to validate

        Returns:
            True if valid, False otherwise
        """
        required_fields = ["system_prompt", "user_prompt_template"]
        for field in required_fields:
            if field not in template or not template[field]:
                logger.warning("Template missing required field: %s", field)
                return False

        # Check that user_prompt_template has content placeholder
        user_tmpl = template["user_prompt_template"]
        if "{content}" not in user_tmpl and "{{content}}" not in user_tmpl:
            logger.warning("user_prompt_template missing {content} placeholder")
            return False

        return True

    def get_or_generate(
        self,
        discipline: str,
        sample_papers: list[dict[str, Any]] | None = None,
    ) -> dict[str, str]:
        """Get existing template or generate a new one.

        Args:
            discipline: Discipline name
            sample_papers: Optional sample papers for generation context

        Returns:
            Template dict with system_prompt and user_prompt_template
        """
        existing = self.prompt_manager.list_templates()
        existing_names = {t["name"] for t in existing}

        if discipline in existing_names:
            return self.prompt_manager.get_template(discipline)

        generated = self.generate_for_discipline(discipline, sample_papers)
        if generated:
            return generated

        # Final fallback to default
        logger.info("Using default template for '%s'", discipline)
        return self.prompt_manager.get_template("default")

    def _generate_via_llm(
        self,
        discipline: str,
        sample_papers: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any] | None:
        """Use LLM to generate a new template."""
        if not _DEPS_AVAILABLE:
            logger.warning("LLM deps not available for template generation")
            return self._generate_fallback(discipline)

        api_key = os.environ.get(self.api_key_env)
        if not api_key:
            logger.warning("API key not set, using fallback template")
            return self._generate_fallback(discipline)

        try:
            user_msg = f"Generate a prompt template for the discipline: {discipline}"
            if sample_papers:
                user_msg += "\n\nSample papers for reference:"
                for i, paper in enumerate(sample_papers[:3], 1):
                    user_msg += f"\n{i}. Title: {paper.get('title', 'N/A')}"
                    if paper.get("abstract"):
                        user_msg += f"\n   Abstract: {paper['abstract'][:200]}..."

            from pydantic import BaseModel as _BM, Field as _F

            class _TemplateResponse(_BM):
                system_prompt: str
                user_prompt_template: str
                description: str = ""
                extraction_focus: list[str] = _F(default_factory=list)

            client = instructor.from_litellm(litellm_completion)
            kwargs: dict[str, Any] = {
                "model": self.model,
                "max_retries": 2,
                "temperature": self.temperature,
                "timeout": 60,
                "messages": [
                    {"role": "system", "content": _GENERATE_SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                "response_model": _TemplateResponse,
            }
            if self.api_base:
                kwargs["api_base"] = self.api_base

            resp: _TemplateResponse = client.chat.completions.create(**kwargs)
            return {
                "system_prompt": resp.system_prompt,
                "user_prompt_template": resp.user_prompt_template,
                "description": resp.description,
                "extraction_focus": resp.extraction_focus,
            }
        except Exception as e:
            logger.warning("LLM template generation failed: %s", e)
            return self._generate_fallback(discipline)

    def _improve_via_llm(
        self,
        current: dict[str, str],
        feedback: str,
    ) -> dict[str, Any] | None:
        """Use LLM to improve an existing template."""
        if not _DEPS_AVAILABLE:
            logger.warning("LLM deps not available for template improvement")
            return None

        api_key = os.environ.get(self.api_key_env)
        if not api_key:
            return None

        try:
            user_msg = (
                f"Current template:\n"
                f"System: {current.get('system_prompt', '')}\n"
                f"User: {current.get('user_prompt_template', '')}\n\n"
                f"Feedback: {feedback}"
            )

            from pydantic import BaseModel as _BM, Field as _F

            class _ImproveResponse(_BM):
                system_prompt: str
                user_prompt_template: str
                improvements: list[str] = _F(default_factory=list)

            client = instructor.from_litellm(litellm_completion)
            kwargs: dict[str, Any] = {
                "model": self.model,
                "max_retries": 2,
                "temperature": self.temperature,
                "timeout": 60,
                "messages": [
                    {"role": "system", "content": _IMPROVE_SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                "response_model": _ImproveResponse,
            }
            if self.api_base:
                kwargs["api_base"] = self.api_base

            resp: _ImproveResponse = client.chat.completions.create(**kwargs)
            return {
                "system_prompt": resp.system_prompt,
                "user_prompt_template": resp.user_prompt_template,
                "improvements": resp.improvements,
            }
        except Exception as e:
            logger.warning("LLM template improvement failed: %s", e)
            return None

    def _generate_fallback(self, discipline: str) -> dict[str, Any]:
        """Generate a basic fallback template when LLM is unavailable."""
        return {
            "system_prompt": (
                f"You are an expert in {discipline}. "
                f"Extract structured knowledge from the given academic paper, "
                f"focusing on {discipline}-specific methodology, findings, and implications."
            ),
            "user_prompt_template": (
                f"Extract structured knowledge from this {discipline} paper:\n"
                f"Title: {{title}}\n"
                f"Authors: {{authors}}\n"
                f"Year: {{year}}\n"
                f"Content: {{content}}"
            ),
            "description": f"Auto-generated fallback template for {discipline}",
            "extraction_focus": ["methodology", "findings", "implications"],
        }

    def _save_template(self, discipline: str, template: dict[str, Any]) -> None:
        """Save a template as a YAML file."""
        self.template_dir.mkdir(parents=True, exist_ok=True)
        filepath = self.template_dir / f"{discipline}.yaml"

        # Prepare YAML data
        yaml_data = {
            "name": discipline,
            "description": template.get("description", ""),
            "system_prompt": template.get("system_prompt", ""),
            "user_prompt_template": template.get("user_prompt_template", ""),
        }
        if "version" in template:
            yaml_data["version"] = template["version"]
        if "auto_generated" in template:
            yaml_data["auto_generated"] = template["auto_generated"]
        if "extraction_focus" in template:
            yaml_data["extraction_focus"] = template["extraction_focus"]

        with open(filepath, "w", encoding="utf-8") as f:
            yaml.dump(yaml_data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

        # Reload prompt manager to pick up new template
        self.prompt_manager._load_templates()
