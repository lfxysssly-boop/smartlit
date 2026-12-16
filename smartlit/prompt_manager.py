"""Prompt template manager for SmartLit.

Loads YAML prompt templates from a configurable directory, supports
per-discipline templates and variable substitution via Jinja2 (optional)
or str.format fallback.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

try:
    from jinja2 import Template as JinjaTemplate

    _HAS_JINJA2 = True
except ImportError:
    _HAS_JINJA2 = False

logger = logging.getLogger(__name__)

# Hardcoded minimal fallback when even the default template is missing.
_FALLBACK_SYSTEM = (
    "You are an academic literature analyst. "
    "Extract structured knowledge from the given paper."
)
_FALLBACK_USER = (
    "Extract structured knowledge from:\n"
    "Title: {title}\n"
    "Authors: {authors}\n"
    "Year: {year}\n"
    "Content: {content}"
)


class PromptManager:
    """Manage and render prompt templates stored as YAML files.

    Parameters
    ----------
    template_dir:
        Directory containing ``.yaml`` template files.
    """

    def __init__(self, template_dir: str | Path = "prompts") -> None:
        self.template_dir = Path(template_dir)
        # Keep workspace overrides, but resolve the built-ins in a wheel too.
        if self.template_dir in (Path("prompts"), Path("prompts/templates")) and not self.template_dir.is_dir():
            self.template_dir = Path(__file__).resolve().parents[1] / self.template_dir
        self._templates: dict[str, dict[str, str]] = {}
        self._descriptions: dict[str, str] = {}
        self._load_templates()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_templates(self) -> None:
        """Walk *template_dir* (and ``templates/`` sub-directory) for YAML files."""
        search_dirs: list[Path] = [self.template_dir]
        templates_sub = self.template_dir / "templates"
        if templates_sub.is_dir():
            search_dirs.append(templates_sub)

        for d in search_dirs:
            if not d.is_dir():
                continue
            for path in sorted(d.glob("*.yaml")):
                try:
                    data = yaml.safe_load(path.read_text(encoding="utf-8"))
                except Exception:
                    logger.warning("Failed to load template: %s", path)
                    continue
                if not isinstance(data, dict):
                    continue
                name = data.get("name", path.stem)
                self._templates[name] = {
                    "system_prompt": data.get("system_prompt", ""),
                    "user_prompt_template": data.get("user_prompt_template", ""),
                }
                self._descriptions[name] = data.get("description", "")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def list_templates(self) -> list[dict[str, str]]:
        """Return a list of ``{name, description}`` for every loaded template."""
        return [
            {"name": name, "description": self._descriptions.get(name, "")}
            for name in self._templates
        ]

    def get_template(self, name: str) -> dict[str, str]:
        """Return ``{system_prompt, user_prompt_template}`` for *name*.

        Falls back to the ``default`` template, then to a hardcoded minimal
        fallback if even ``default`` is unavailable.
        """
        if name in self._templates:
            return dict(self._templates[name])

        logger.info("Template '%s' not found, falling back to 'default'.", name)
        if "default" in self._templates:
            return dict(self._templates["default"])

        logger.warning("No 'default' template found; using hardcoded fallback.")
        return {
            "system_prompt": _FALLBACK_SYSTEM,
            "user_prompt_template": _FALLBACK_USER,
        }

    def render(self, name: str, variables: dict[str, Any]) -> str:
        """Render the *user_prompt_template* of the named template with *variables*.

        Uses Jinja2 when available, otherwise ``str.format()``.
        """
        tmpl = self.get_template(name)
        raw = tmpl["user_prompt_template"]
        return _render_string(raw, variables)



    @staticmethod
    def merge_templates(default_tmpl: dict[str, str], custom_tmpl: dict[str, str], mode: str = "append") -> dict[str, str]:
        """Merge custom template into default according to *mode*.

        Modes:
        - append: custom content appended to default (current behavior)
        - replace_empty: only fill empty fields in default with custom
        - merge: custom overrides default for same-name fields
        """
        if mode == "append":
            result = dict(default_tmpl)
            for key, val in custom_tmpl.items():
                if val and key in result:
                    result[key] = (result[key] + "\n" + val) if result[key] else val
                elif val:
                    result[key] = val
            return result

        elif mode == "replace_empty":
            result = dict(default_tmpl)
            for key, val in custom_tmpl.items():
                if val and key in result and not result[key].strip():
                    result[key] = val
                elif val and key not in result:
                    result[key] = val
            return result

        elif mode == "merge":
            result = dict(default_tmpl)
            for key, val in custom_tmpl.items():
                if val:
                    result[key] = val
            return result

        else:
            logger.warning("Unknown hybrid mode %r, falling back to append", mode)
            return PromptManager.merge_templates(default_tmpl, custom_tmpl, "append")
    @staticmethod
    def load_custom(path) -> dict:
        """Load a custom prompt from a file (.txt, .yaml, .md)."""
        path_obj = Path(path) if not isinstance(path, Path) else path
        if not path_obj.exists():
            raise FileNotFoundError(f'Custom prompt file not found: {path_obj}')
        content = path_obj.read_text(encoding='utf-8')
        if path_obj.suffix in ('.yaml', '.yml'):
            import yaml
            data = yaml.safe_load(content)
            if isinstance(data, dict):
                return {
                    'system_prompt': data.get('system_prompt', ''),
                    'user_prompt_template': data.get('user_prompt_template', '{content}'),
                }
            raise ValueError('YAML prompt must be a dict')
        return {
            'system_prompt': content.strip(),
            'user_prompt_template': '{content}',
        }

# ------------------------------------------------------------------
# Rendering helpers
# ------------------------------------------------------------------


def _render_string(template_str: str, variables: dict[str, Any]) -> str:
    """Render *template_str* using Jinja2 if present, else ``str.format``."""
    import re

    def _safe_format(s: str, v: dict[str, Any]) -> str:
        try:
            return s.format(**v)
        except KeyError:
            def _replace(match: "re.Match[str]") -> str:
                key = match.group(1)
                return str(v.get(key, ""))
            return re.sub(r"\{(\w+)\}", _replace, s)

    if _HAS_JINJA2:
        # If template uses {{ }} (Jinja2 syntax), use Jinja2 directly
        if "{{" in template_str:
            return JinjaTemplate(template_str).render(**variables)
        # Otherwise try str.format (for {var} syntax)
        return _safe_format(template_str, variables)
    return _safe_format(template_str, variables)