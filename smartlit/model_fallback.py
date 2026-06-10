"""Model automatic fallback chain (Phase 5 T5.1)."""
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)


class ModelFallbackError(Exception):
    """All models in the fallback chain failed."""

    def __init__(self, errors: list[dict[str, Any]]):
        self.errors = errors
        summary = "; ".join(
            f"{e['model']}({e['attempt']}): {e['error']}" for e in errors
        )
        super().__init__(f"All models failed: {summary}")


class ModelFallbackChain:
    """Attempts LLM calls across a list of models with per-model retries.

    Usage:
        chain = ModelFallbackChain(
            models=["gpt-4o-mini", "gpt-4o"],
            retry_per_model=2,
            timeout_per_model=60,
            call_fn=my_litellm_call_function,
        )
        result = chain.call(system_prompt, user_prompt, response_model)
    """

    def __init__(
        self,
        models: list[str],
        call_fn,
        retry_per_model: int = 2,
        timeout_per_model: int = 60,
        local_fallback_model: str | None = None,
    ) -> None:
        if not models and not local_fallback_model:
            raise ValueError("At least one model or local_fallback_model is required")
        self.models = list(models)
        self.call_fn = call_fn
        self.retry_per_model = max(1, retry_per_model)
        self.timeout_per_model = max(1, timeout_per_model)
        self.local_fallback_model = local_fallback_model

    def call(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: type,
    ) -> Any:
        """Try models in order, with retries per model. Returns first success."""
        all_errors: list[dict[str, Any]] = []
        all_models = list(self.models)
        if self.local_fallback_model:
            all_models.append(self.local_fallback_model)

        for model in all_models:
            for attempt in range(1, self.retry_per_model + 1):
                start = time.monotonic()
                try:
                    logger.info(
                        "Trying model=%s attempt=%d/%d", model, attempt, self.retry_per_model
                    )
                    result = self.call_fn(
                        model=model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        response_model=response_model,
                        timeout=self.timeout_per_model,
                    )
                    elapsed = time.monotonic() - start
                    logger.info("Model=%s succeeded in %.2fs", model, elapsed)
                    return result
                except Exception as exc:
                    elapsed = time.monotonic() - start
                    error_info = {
                        "model": model,
                        "attempt": attempt,
                        "error": str(exc),
                        "elapsed": round(elapsed, 2),
                    }
                    all_errors.append(error_info)
                    logger.warning(
                        "Model=%s attempt=%d failed in %.2fs: %s",
                        model, attempt, elapsed, exc,
                    )

        raise ModelFallbackError(all_errors)