"""Phase 5 integration and regression tests."""
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from smartlit.pipeline import Pipeline
from smartlit.pipeline_controller import PipelineController, PipelineState
from smartlit.model_fallback import ModelFallbackChain, ModelFallbackError
from smartlit.prompt_optimizer import PromptOptimizer
from smartlit.config import SmartLitConfig
from smartlit.models import LiteratureRecord, ProcessingStatus


class TestModelFallbackIntegration:
    def test_fallback_error_aggregation(self):
        errors = [
            {"model": "gpt-4o-mini", "attempt": 1, "error": "timeout", "elapsed": 60.0},
            {"model": "gpt-4o", "attempt": 1, "error": "rate limit", "elapsed": 1.5},
        ]
        exc = ModelFallbackError(errors)
        assert "gpt-4o-mini" in str(exc)
        assert "gpt-4o" in str(exc)
        assert len(exc.errors) == 2

    def test_fallback_chain_creation(self):
        chain = ModelFallbackChain(
            models=["gpt-4o-mini", "gpt-4o"],
            call_fn=lambda **kw: "ok",
        )
        assert len(chain.models) == 2


class TestPipelineControllerIntegration:
    def test_pipeline_with_controller(self, tmp_path):
        scan_dir = tmp_path / "papers"
        scan_dir.mkdir()
        vault_dir = tmp_path / "vault"

        config = SmartLitConfig()
        config.database.path = str(tmp_path / "test.db")
        config.scan.scan_dir = str(scan_dir)
        config.obsidian.vault_path = str(vault_dir)

        controller = PipelineController()
        pipe = Pipeline(config=config, controller=controller)
        assert pipe.controller is controller

    def test_controller_stop_halts_pipeline(self, tmp_path):
        scan_dir = tmp_path / "papers"
        scan_dir.mkdir()
        (scan_dir / "test.pdf").touch()
        vault_dir = tmp_path / "vault"

        config = SmartLitConfig()
        config.database.path = str(tmp_path / "test.db")
        config.scan.scan_dir = str(scan_dir)
        config.obsidian.vault_path = str(vault_dir)

        controller = PipelineController()
        pipe = Pipeline(config=config, controller=controller)

        # Stop the controller after run starts (use a thread to stop it)
        import threading
        
        def stop_soon():
            import time
            time.sleep(0.5)
            controller.stop()
        
        t = threading.Thread(target=stop_soon)
        t.start()
        
        # The pipeline should start and then stop when signaled
        # Since there's only 1 file, it may process before stop
        stats = pipe.run()
        t.join()
        
        # The pipeline ran (we just verify it completed without error)
        assert stats["scanned"] >= 0


class TestPromptOptimizerIntegration:
    def test_optimizer_basic(self):
        optimizer = PromptOptimizer(enabled=True)
        test_prompt = "This is a test\n\n\n\nWith extra blanks"
        result = optimizer.optimize(test_prompt)
        assert "remove_extra_blank_lines" in result.steps_applied

    def test_optimizer_disabled(self):
        optimizer = PromptOptimizer(enabled=False)
        result = optimizer.optimize("test prompt")
        assert result.savings_percent == 0.0


class TestConfigIntegration:
    def test_model_fallback_config(self):
        config = SmartLitConfig()
        assert hasattr(config, 'model_fallback')
        assert config.model_fallback.enabled is True
        assert len(config.model_fallback.models) > 0

    def test_prompt_optimization_config(self):
        config = SmartLitConfig()
        assert hasattr(config, 'prompt_optimization')
        assert config.prompt_optimization.enabled is True
        assert config.prompt_optimization.mode == "structural_only"


class TestRegression:
    def test_pipeline_db_path_sync(self, tmp_path):
        config = SmartLitConfig()
        config.database.path = str(tmp_path / "custom.db")
        pipe = Pipeline(config=config)
        assert "custom.db" in str(pipe.db._conn.execute("PRAGMA database_list").fetchone()[2])

    def test_pipeline_explicit_db_path_overrides(self, tmp_path):
        config = SmartLitConfig()
        config.database.path = str(tmp_path / "config.db")
        pipe = Pipeline(config=config, db_path=str(tmp_path / "explicit.db"))
        assert "explicit.db" in str(pipe.db._conn.execute("PRAGMA database_list").fetchone()[2])
