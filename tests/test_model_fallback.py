"""Tests for ModelFallbackChain (Phase 5 T5.1)."""
import logging
import pytest
from unittest.mock import MagicMock, patch, call

from smartlit.model_fallback import ModelFallbackChain, ModelFallbackError


class TestModelFallbackChain:
    """Core fallback chain behaviour."""

    def test_single_model_success(self):
        call_fn = MagicMock(return_value="ok")
        chain = ModelFallbackChain(models=["m1"], call_fn=call_fn, retry_per_model=2)
        result = chain.call("sys", "usr", str)
        assert result == "ok"
        call_fn.assert_called_once()

    def test_first_model_fails_fallback_to_second(self):
        call_fn = MagicMock(side_effect=[RuntimeError("fail"), "ok"])
        chain = ModelFallbackChain(models=["m1", "m2"], call_fn=call_fn, retry_per_model=1)
        result = chain.call("sys", "usr", str)
        assert result == "ok"
        assert call_fn.call_count == 2
        assert call_fn.call_args_list[1].kwargs["model"] == "m2"

    def test_all_models_fail_raises(self):
        call_fn = MagicMock(side_effect=RuntimeError("boom"))
        chain = ModelFallbackChain(models=["m1", "m2"], call_fn=call_fn, retry_per_model=1)
        with pytest.raises(ModelFallbackError) as exc_info:
            chain.call("sys", "usr", str)
        assert len(exc_info.value.errors) == 2

    def test_local_fallback_used_when_cloud_fails(self):
        call_fn = MagicMock(side_effect=[RuntimeError("c1"), RuntimeError("c2"), "local_ok"])
        chain = ModelFallbackChain(
            models=["gpt-4o-mini", "gpt-4o"],
            call_fn=call_fn,
            retry_per_model=1,
            local_fallback_model="ollama/llama3",
        )
        result = chain.call("sys", "usr", str)
        assert result == "local_ok"
        assert call_fn.call_args_list[2].kwargs["model"] == "ollama/llama3"

    def test_retry_per_model_succeeds_on_second_attempt(self):
        call_fn = MagicMock(side_effect=[RuntimeError("once"), "ok"])
        chain = ModelFallbackChain(models=["m1"], call_fn=call_fn, retry_per_model=2)
        result = chain.call("sys", "usr", str)
        assert result == "ok"
        assert call_fn.call_count == 2
        assert call_fn.call_args_list[0].kwargs["model"] == "m1"
        assert call_fn.call_args_list[1].kwargs["model"] == "m1"

    def test_timeout_passed_correctly(self):
        call_fn = MagicMock(return_value="ok")
        chain = ModelFallbackChain(
            models=["m1"], call_fn=call_fn, retry_per_model=1, timeout_per_model=30
        )
        chain.call("sys", "usr", str)
        assert call_fn.call_args.kwargs["timeout"] == 30

    def test_empty_models_without_local_raises(self):
        with pytest.raises(ValueError, match="At least one model"):
            ModelFallbackChain(models=[], call_fn=MagicMock())

    def test_empty_models_with_local_is_valid(self):
        call_fn = MagicMock(return_value="ok")
        chain = ModelFallbackChain(
            models=[], call_fn=call_fn, retry_per_model=1, local_fallback_model="local"
        )
        result = chain.call("sys", "usr", str)
        assert result == "ok"
        assert call_fn.call_args.kwargs["model"] == "local"

    def test_call_fn_receives_correct_args(self):
        call_fn = MagicMock(return_value="ok")
        chain = ModelFallbackChain(
            models=["gpt-4o-mini"], call_fn=call_fn, retry_per_model=1, timeout_per_model=45
        )
        chain.call("system_p", "user_p", list)
        call_fn.assert_called_once_with(
            model="gpt-4o-mini",
            system_prompt="system_p",
            user_prompt="user_p",
            response_model=list,
            timeout=45,
        )

    def test_error_aggregation_in_exception(self):
        call_fn = MagicMock(side_effect=[RuntimeError("e1"), RuntimeError("e2"), RuntimeError("e3")])
        chain = ModelFallbackChain(
            models=["m1", "m2"],
            call_fn=call_fn,
            retry_per_model=1,
            local_fallback_model="m3",
        )
        with pytest.raises(ModelFallbackError) as exc_info:
            chain.call("sys", "usr", str)
        err = exc_info.value
        assert len(err.errors) == 3
        assert [e["model"] for e in err.errors] == ["m1", "m2", "m3"]
        assert [e["attempt"] for e in err.errors] == [1, 1, 1]

    def test_error_message_format(self):
        call_fn = MagicMock(side_effect=[RuntimeError("bad1"), RuntimeError("bad2")])
        chain = ModelFallbackChain(models=["a", "b"], call_fn=call_fn, retry_per_model=1)
        with pytest.raises(ModelFallbackError, match="All models failed:"):
            chain.call("sys", "usr", str)

    def test_error_stores_original_exception_strings(self):
        call_fn = MagicMock(side_effect=[ValueError("val_err"), TimeoutError("to_err")])
        chain = ModelFallbackChain(models=["m1", "m2"], call_fn=call_fn, retry_per_model=1)
        with pytest.raises(ModelFallbackError) as exc_info:
            chain.call("sys", "usr", str)
        assert exc_info.value.errors[0]["error"] == "val_err"
        assert exc_info.value.errors[1]["error"] == "to_err"

    def test_logging_on_success(self, caplog):
        call_fn = MagicMock(return_value="ok")
        chain = ModelFallbackChain(models=["m1"], call_fn=call_fn, retry_per_model=1)
        with caplog.at_level(logging.INFO, logger="smartlit.model_fallback"):
            chain.call("sys", "usr", str)
        assert any("Trying model=m1 attempt=1/1" in r.message for r in caplog.records)
        assert any("Model=m1 succeeded" in r.message for r in caplog.records)

    def test_logging_on_failure(self, caplog):
        call_fn = MagicMock(side_effect=RuntimeError("fail"))
        chain = ModelFallbackChain(models=["m1"], call_fn=call_fn, retry_per_model=1)
        with caplog.at_level(logging.WARNING, logger="smartlit.model_fallback"):
            with pytest.raises(ModelFallbackError):
                chain.call("sys", "usr", str)
        assert any("Model=m1 attempt=1 failed" in r.message for r in caplog.records)

    def test_retry_per_model_minimum_is_one(self):
        chain = ModelFallbackChain(models=["m1"], call_fn=MagicMock(), retry_per_model=0)
        assert chain.retry_per_model == 1

    def test_timeout_per_model_minimum_is_one(self):
        chain = ModelFallbackChain(models=["m1"], call_fn=MagicMock(), timeout_per_model=-5)
        assert chain.timeout_per_model == 1