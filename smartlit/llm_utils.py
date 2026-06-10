"""Shared LLM calling utilities for SmartLit (Phase 4 P4.1).

Centralizes LiteLLM availability checks, model fallback selection, and
API credential resolution so engine modules can reuse the same logic
without duplicating implementation details.
"""
from __future__ import annotations

import os
from typing import Any

from smartlit.config import SmartLitConfig
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.llm_utils")

try:
    from litellm import completion as litellm_completion
    _LITELLM_AVAILABLE = True
except ImportError:
    _LITELLM_AVAILABLE = False


def is_litellm_available() -> bool:
    """Return whether litellm is importable."""
    return _LITELLM_AVAILABLE


def _resolve_models(config: SmartLitConfig) -> list[str]:
    """Resolve the model list from config, respecting fallback settings."""
    if config.model_fallback.enabled:
        return config.model_fallback.models
    return [config.ai.model]


def call_llm(
    config: SmartLitConfig,
    prompt: str,
    *,
    temperature: float = 0.3,
    max_tokens: int = 2048,
) -> tuple[str, str, int]:
    """Call LLM via LiteLLM with model fallback chain.

    Args:
        config: SmartLit configuration with AI and model-fallback settings.
        prompt: The user prompt to send.
        temperature: Sampling temperature.
        max_tokens: Maximum tokens in the response.

    Returns:
        Tuple of (answer_text, model_used, tokens_used).
    """
    if not _LITELLM_AVAILABLE:
        return (
            "LLM 服务不可用 (litellm 未安装)。请运行: pip install litellm",
            "none",
            0,
        )

    models = _resolve_models(config)
    api_key = os.environ.get(config.ai.api_key_env, "")

    last_error: Exception | None = None
    for model in models:
        try:
            kwargs: dict[str, Any] = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if api_key:
                kwargs["api_key"] = api_key
            if config.ai.api_base:
                kwargs["api_base"] = config.ai.api_base

            resp = litellm_completion(**kwargs)
            answer = resp.choices[0].message.content or ""
            usage = getattr(resp, "usage", None)
            tokens = getattr(usage, "total_tokens", 0) if usage else 0
            return answer.strip(), model, tokens
        except Exception as exc:
            last_error = exc
            logger.warning("LLM call failed for model %s: %s", model, exc)
            continue

    return (
        f"所有 LLM 调用均失败: {last_error}",
        "none",
        0,
    )
