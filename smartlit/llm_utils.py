"""Call configured language models; loopback models never need cloud keys."""

from __future__ import annotations

import ipaddress
import os
from urllib.parse import urlsplit, urlunsplit

from smartlit.config import SmartLitConfig
from smartlit.utils.logger import setup_logger

logger = setup_logger("smartlit.llm_utils")
try:
    from litellm import completion as litellm_completion
    from litellm import get_llm_provider

    _LITELLM_AVAILABLE = True
except ImportError:
    _LITELLM_AVAILABLE = False


def is_litellm_available() -> bool:
    """Return whether LiteLLM is importable."""
    return _LITELLM_AVAILABLE


def local_openai_base(value: str | None) -> str | None:
    """Recognize HTTP(S) loopback URLs only (not a LAN or arbitrary hostname)."""
    if not value:
        return None
    parsed = urlsplit(value)
    host = parsed.hostname or ""
    if host == "localhost":
        host = "127.0.0.1"
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        return None
    if not loopback:
        return None
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path.rstrip("/") not in {"", "/v1"}
    ):
        raise ValueError("Use an HTTP(S) loopback model URL ending in /v1.")
    authority = f"[{host}]" if ":" in host else host
    if parsed.port is not None:
        authority += f":{parsed.port}"
    return urlunsplit((parsed.scheme, authority, "/v1", "", ""))


def local_model_name(model: str) -> str:
    """LiteLLM's provider prefix is not part of the loopback server's model ID."""
    return model.removeprefix("openai/")


def openai_local_client(base_url: str, key_env: str, timeout: float):
    """Use a direct connection, ignoring proxies, redirects and ambient cloud keys."""
    from httpx import Client
    from openai import OpenAI

    key = os.environ.get(key_env) if key_env != "OPENAI_API_KEY" else None
    return OpenAI(
        base_url=base_url,
        api_key=key or "smartlit-local",
        timeout=timeout,
        max_retries=0,
        http_client=Client(timeout=timeout, trust_env=False, follow_redirects=False),
    )


def _provider(model: str) -> str | None:
    try:
        return get_llm_provider(model)[1]
    except Exception:
        return None


def _resolve_models(config: SmartLitConfig) -> list[str]:
    primary = config.ai.model
    if not config.model_fallback.enabled or config.ai.api_base:
        return [primary]
    provider = _provider(primary)
    if not provider:
        return [primary]
    # A key and permission for one provider must not be reused with another.
    return list(
        dict.fromkeys(
            [
                primary,
                *(
                    name
                    for name in config.model_fallback.models
                    if _provider(name) == provider
                ),
            ]
        )
    )


def call_llm(
    config: SmartLitConfig,
    prompt: str,
    *,
    temperature: float = 0.3,
    max_tokens: int = 2048,
) -> tuple[str, str, int]:
    """Return the answer, model, and token usage, or 'none' on unavailable inference."""
    messages = [{"role": "user", "content": prompt}]

    def unpack(response, model):
        usage = getattr(response, "usage", None)
        answer = response.choices[0].message.content or ""
        return answer.strip(), model, (getattr(usage, "total_tokens", 0) or 0)

    try:
        base = local_openai_base(config.ai.api_base)
        if base:
            with openai_local_client(
                base, config.ai.api_key_env, config.ai.timeout_seconds
            ) as client:
                response = client.chat.completions.create(
                    model=local_model_name(config.ai.model),
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            return unpack(response, config.ai.model)
    except Exception as exc:
        logger.warning("Local model unavailable (%s)", type(exc).__name__)
        return "本地模型不可用。请检查模型服务和配置。", "none", 0

    if not _LITELLM_AVAILABLE:
        return "LLM 服务不可用 (litellm 未安装)。", "none", 0
    api_key = os.environ.get(config.ai.api_key_env, "")
    if not api_key:
        return "未配置可用的模型连接。", "none", 0

    timeout = config.ai.timeout_seconds
    if config.model_fallback.enabled:
        timeout = min(timeout, config.model_fallback.timeout_per_model)
    for model in _resolve_models(config):
        try:
            kwargs = {"api_base": config.ai.api_base} if config.ai.api_base else {}
            response = litellm_completion(
                model=model,
                messages=messages,
                api_key=api_key,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout,
                num_retries=0,
                **kwargs,
            )
            return unpack(response, model)
        except Exception as exc:
            logger.warning("Model call failed (%s)", type(exc).__name__)
    return "模型调用失败。请检查模型服务和配置。", "none", 0
