"""Synthetic regression tests for local model routing and evidence-rich outputs."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

from smartlit.config import SmartLitConfig
from smartlit.db import Database
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.rag_engine import RAGEngine
from smartlit.synthesis_engine import SynthesisEngine
from smartlit.vector_store import VectorStore


def test_shared_llm_can_use_explicit_local_model_without_external_credentials(
    monkeypatch,
):
    from smartlit import llm_utils

    config = SmartLitConfig()
    config.ai.model = "openai/my-local-model"
    config.ai.api_base = "http://127.0.0.1:8101/v1"
    config.ai.timeout_seconds = 12
    # The default cross-provider fallback list must not run during local use.
    assert config.model_fallback.enabled
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    remote = Mock(side_effect=AssertionError("no remote model may run"))
    monkeypatch.setattr(llm_utils, "litellm_completion", remote)
    create = Mock(
        return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Local answer"))],
            usage=SimpleNamespace(total_tokens=19),
        )
    )
    client = Mock()
    client.__enter__ = Mock(
        return_value=SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
        )
    )
    client.__exit__ = Mock(return_value=False)
    openai = Mock(return_value=client)
    monkeypatch.setattr("openai.OpenAI", openai)
    assert llm_utils.call_llm(config, "Synthetic input") == (
        "Local answer",
        config.ai.model,
        19,
    )
    remote.assert_not_called()
    assert create.call_args.kwargs["model"] == "my-local-model"
    assert openai.call_args.kwargs["base_url"] == config.ai.api_base
    assert openai.call_args.kwargs["timeout"] == 12
    assert openai.call_args.kwargs["max_retries"] == 0


def test_remote_model_without_configured_credential_is_not_called(monkeypatch):
    from smartlit import llm_utils

    config = SmartLitConfig()
    config.ai.api_key_env = "SMARTLIT_TEST_EXPLICIT_MODEL_KEY"
    monkeypatch.delenv(config.ai.api_key_env, raising=False)
    # Unrelated ambient provider credentials are not user configuration.
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-placeholder")
    remote = Mock(
        side_effect=AssertionError("must not use unrelated ambient provider keys")
    )
    monkeypatch.setattr(llm_utils, "litellm_completion", remote)
    assert llm_utils.call_llm(config, "Synthetic input")[1:] == ("none", 0)
    remote.assert_not_called()


def test_extractor_uses_local_endpoint_without_secret(monkeypatch):
    from prompts.extraction_schemas import ExtractedKnowledge
    from smartlit import ai_engine

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    engine = ai_engine.AIEngine(
        "openai/local-test", api_base="http://127.0.0.1:8101/v1"
    )
    create = Mock(return_value=ExtractedKnowledge(title="Synthetic controls paper"))
    mock_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    monkeypatch.setattr(
        ai_engine.instructor, "from_openai", Mock(return_value=mock_client)
    )
    result = engine._call_llm(
        "Only extract supported facts.", "Synthetic controls paper"
    )
    assert result.title == "Synthetic controls paper"
    assert create.call_args.kwargs["model"] == "local-test"


def _record(path, file_id, text, page):
    parse = path / f"{file_id}.json"
    parse.write_text(
        json.dumps(
            {
                "source_pdf": "/private/not-a-public-url.pdf",
                "metadata": {"pages": 3},
                "page_texts": [{"page": page, "text": text}],
            }
        ),
        encoding="utf-8",
    )
    return LiteratureRecord(
        file_id=file_id,
        file_hash=file_id,
        original_path=path / f"{file_id}.pdf",
        title=f"Study {file_id}",
        status=ProcessingStatus.COMPLETED,
        mineru_output_path=parse,
    )


def test_synthesis_uses_parsed_evidence_and_does_not_overstate_verification(
    tmp_path, monkeypatch
):
    config = SmartLitConfig()
    config.database.path = str(tmp_path / "record.db")
    db = Database(config.database.path)
    db.upsert_record(
        _record(tmp_path, "a", "The calibrated marker measured 37.6 C.", 3)
    )
    db.upsert_record(
        _record(tmp_path, "b", "The independent control remained 35.1 C.", 2)
    )
    db.close()

    generate = Mock(
        return_value=(
            "The marker measured 37.6 C [1]. Control was 35.1 C [2].",
            "qwen-local",
            23,
        )
    )
    monkeypatch.setattr("smartlit.synthesis_engine.call_llm", generate)
    result = SynthesisEngine(config).generate(["a", "b", "a", "missing"], language="en")
    prompt = generate.call_args.args[1]
    assert (
        "37.6 C." in prompt and "35.1 C." in prompt and "not-a-public-url" not in prompt
    )
    assert result["mode"] == "generated"
    assert result["citation_check"]["status"] == "valid"
    assert result["verified"] is False  # Existence of a citation is not a fact check.
    assert result["missing_file_ids"] == ["missing"]
    assert [c["file_id"] for c in result["citations"]] == ["a", "b"]
    assert result["citations"][0]["evidence"][0] == {
        "kind": "page",
        "page": 3,
        "excerpt": "The calibrated marker measured 37.6 C.",
    }
    assert "not-a-public-url" not in json.dumps(result)
    generate.return_value = ("Provider unavailable", "none", 0)
    offline = SynthesisEngine(config).generate(["a", "b"], language="en")
    assert offline["mode"] == "evidence_only"
    assert "37.6 C." in offline["content"]
    assert "Provider unavailable" not in offline["content"]
    assert offline["citation_check"]["status"] == "not_run"


def test_model_verdict_and_valid_marker_without_real_quote_are_not_verification(
    tmp_path, monkeypatch
):
    config = SmartLitConfig()
    monkeypatch.setattr("smartlit.vector_store._model_cached", lambda: False)
    store = VectorStore(str(tmp_path / "index"))
    store.index_record(
        _record(tmp_path, "a", "The calibrated marker measured 37.6 C.", 3)
    )
    responses = iter(
        [
            ("The calibrated marker measured 95 C [1].", "model", 18),
            (
                json.dumps(
                    {
                        "verified": True,
                        "hallucination_count": 0,
                        "issues": [],
                        "evidence": [
                            {
                                "source": 1,
                                "quote": "The calibrated marker measured 95 C.",
                            }
                        ],
                    }
                ),
                "model",
                24,
            ),
        ]
    )
    monkeypatch.setattr(
        "smartlit.rag_engine.call_llm", lambda *a, **kw: next(responses)
    )
    result = RAGEngine(store, config).query(
        "calibrated marker", language="en", generate=True
    )
    assert result["layers"]["fact_verification"]["verified"] is False
    assert result["mode"] == "retrieval_only"
    assert result["generation"]["status"] == "rejected"
    assert result["generation"]["reason"] == "evidence_not_verified"
    assert "95" not in result["answer"]
    assert result["sources"][0]["page"] == 3


def test_extract_does_not_persist_unsupported_identifiers(monkeypatch):
    from prompts.extraction_schemas import ExtractedKnowledge, KeyFinding
    from smartlit.ai_engine import AIEngine

    engine = AIEngine()

    def fake_model(*_):
        return ExtractedKnowledge(
            title="Synthetic controls study",
            doi="10.1234/not-in-paper",
            key_findings=[
                KeyFinding(
                    statement="42 probes", evidence="42 probes", citations=[1, 7]
                )
            ],
        )

    monkeypatch.setattr(engine, "_call_llm", fake_model)
    result = engine.extract("Synthetic study used 42 probes [1].")
    assert result is not None
    assert result.doi is None
    assert result.key_findings[0].citations == [1]


def test_uncited_verbatim_answer_can_link_only_to_its_exact_source(
    tmp_path, monkeypatch
):
    config = SmartLitConfig()
    monkeypatch.setattr("smartlit.vector_store._model_cached", lambda: False)
    store = VectorStore(str(tmp_path / "index"))
    evidence = "The calibrated marker measured 37.6 C."
    store.index_record(_record(tmp_path, "a", evidence, 3))
    generate = Mock(return_value=(evidence, "model", 18))
    monkeypatch.setattr("smartlit.rag_engine.call_llm", generate)
    result = RAGEngine(store, config).query(
        "calibrated marker", language="en", generate=True
    )
    assert result["answer"] == evidence + " [1]"
    assert result["citation_check"]["method"] == "exact_excerpt"
    assert result["layers"]["fact_verification"]["note"] == "verbatim_excerpt_matched"
    generate.assert_called_once()


def test_uncited_chinese_rephrasing_falls_back_to_physical_evidence(
    tmp_path, monkeypatch
):
    config = SmartLitConfig()
    monkeypatch.setattr("smartlit.vector_store._model_cached", lambda: False)
    store = VectorStore(str(tmp_path / "index"))
    evidence = "The calibrated marker measured 37.6 C."
    store.index_record(_record(tmp_path, "a", evidence, 3))
    draft = "实验结果表明，标记在37.6摄氏度时测量。"
    generate = Mock(return_value=(draft, "local-model", 18))
    monkeypatch.setattr("smartlit.rag_engine.call_llm", generate)
    result = RAGEngine(store, config).query("calibrated marker", generate=True)
    assert result["mode"] == "retrieval_only"
    assert result["generation"]["status"] == "rejected"
    assert result["generation"]["reason"] == "missing_citations"
    assert result["generation"]["tokens_used"] == 18
    assert result["citation_check"]["status"] == "not_run"
    assert result["layers"]["fact_verification"]["verified"] is False
    assert draft not in result["answer"]
    assert (
        result["sources"][0]["page"] == 3
        and result["sources"][0]["excerpt"] == evidence
    )
    generate.assert_called_once()


def test_paraphrase_review_does_not_become_independent_fact_verification(
    tmp_path, monkeypatch
):
    config = SmartLitConfig()
    monkeypatch.setattr("smartlit.vector_store._model_cached", lambda: False)
    store = VectorStore(str(tmp_path / "index"))
    evidence = "The calibrated marker measured 37.6 C."
    store.index_record(_record(tmp_path, "a", evidence, 3))
    review = json.dumps(
        {
            "verified": True,
            "hallucination_count": 0,
            "issues": [],
            "evidence": [{"source": 1, "quote": evidence}],
        }
    )
    generate = Mock(
        side_effect=[
            ("The measurement of the calibrated marker was 37.6 C [1].", "model", 18),
            (review, "model", 24),
        ]
    )
    monkeypatch.setattr("smartlit.rag_engine.call_llm", generate)
    result = RAGEngine(store, config).query(
        "calibrated marker", language="en", generate=True
    )
    assert result["mode"] == "generated"
    assert result["citation_check"]["method"] == "reviewed_draft"
    check = result["layers"]["fact_verification"]
    assert check["model_review_passed"] and check["requires_human_review"]
    assert check["verified"] is False
    assert check["evidence"] == [{"source": 1, "quote": evidence}]
