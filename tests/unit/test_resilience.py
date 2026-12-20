from types import SimpleNamespace

import pytest

from knowledgehub.reliability import resilience
from knowledgehub.reliability.models import ResilientChatModel


@pytest.fixture(autouse=True)
def reset_breakers():
    resilience._breakers.clear()
    yield
    resilience._breakers.clear()


def test_transient_failures_retry_with_exponential_backoff():
    attempts = []
    delays = []

    def primary():
        attempts.append(1)
        if len(attempts) < 3:
            raise TimeoutError("temporary")
        return "primary"

    assert resilience.run_with_recovery(
        primary, lambda: "fallback", name="retry-test", sleep=delays.append,
        attempts=3,
    ) == "primary"
    assert len(attempts) == 3
    assert delays == [0.25, 0.5]


def test_permanent_error_skips_retry_and_uses_fallback():
    attempts = []

    def primary():
        attempts.append(1)
        raise ValueError("bad key")

    assert resilience.run_with_recovery(
        primary, lambda: "groq", name="fallback-test", sleep=lambda _: None,
    ) == "groq"
    assert len(attempts) == 1


def test_wrapped_timeout_and_rate_limit_are_retryable():
    try:
        raise TimeoutError("provider timeout")
    except TimeoutError as cause:
        wrapped = RuntimeError("provider request failed")
        wrapped.__cause__ = cause
    assert resilience.is_transient(wrapped)
    assert resilience.is_transient(SimpleNamespace(status_code=429, __cause__=None, __context__=None))


def test_open_circuit_skips_primary_then_allows_one_recovery_probe():
    now = [0.0]
    breaker = resilience.CircuitBreaker(threshold=2, cooldown=10, clock=lambda: now[0])
    resilience._breakers["provider"] = breaker
    attempts = []

    def primary():
        attempts.append(1)
        if len(attempts) <= 2:
            raise ValueError("unavailable")
        return "recovered"

    for _ in range(2):
        assert resilience.run_with_recovery(primary, lambda: "fallback", name="provider") == "fallback"
    assert resilience.run_with_recovery(primary, lambda: "fallback", name="provider") == "fallback"
    assert len(attempts) == 2
    now[0] = 11
    assert resilience.run_with_recovery(primary, lambda: "fallback", name="provider") == "recovered"
    assert breaker.failures == 0


def test_timeout_uses_fallback_and_both_provider_failures_raise():
    import threading

    blocker = threading.Event()
    assert resilience.run_with_recovery(
        lambda: blocker.wait(1), lambda: "fallback", name="timeout-test",
        attempts=1, timeout=0.01,
    ) == "fallback"
    with pytest.raises(ValueError, match="fallback failed"):
        resilience.run_with_recovery(
            lambda: (_ for _ in ()).throw(ValueError("primary failed")),
            lambda: (_ for _ in ()).throw(ValueError("fallback failed")),
            name="both-fail", attempts=1,
        )


def test_stream_switches_before_first_chunk_but_never_duplicates_partial_output():
    def unavailable():
        raise TimeoutError("stream unavailable")
        yield "never"

    assert list(resilience.stream_with_recovery(
        unavailable, lambda: iter(["groq"]), name="stream-test", attempts=1,
    )) == ["groq"]

    def partial():
        yield "first"
        raise TimeoutError("after first chunk")

    used = []
    stream = resilience.stream_with_recovery(
        partial, lambda: used.append(1) or iter(["duplicate"]),
        name="partial-stream", attempts=2, sleep=lambda _: None,
    )
    assert next(stream) == "first"
    with pytest.raises(TimeoutError):
        list(stream)
    assert used == []


def test_chat_model_fallback_and_tool_binding():
    class FakeModel:
        def __init__(self, result=None, error=None):
            self.result = result
            self.error = error
            self.bound = False

        def invoke(self, *_args, **_kwargs):
            if self.error:
                raise self.error
            return self.result

        def bind_tools(self, _tools):
            self.bound = True
            return self

    primary = FakeModel(error=ValueError("failed"))
    fallback = FakeModel(result="groq answer")
    model = ResilientChatModel(primary, fallback).bind_tools(["lookup"])
    assert model.invoke("question") == "groq answer"
    assert primary.bound and fallback.bound


def test_prompt_pipeline_receives_fallback_message():
    from langchain_core.messages import AIMessage
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    class Primary:
        def invoke(self, *_args, **_kwargs):
            raise ValueError("provider unavailable")

    class Fallback:
        def invoke(self, *_args, **_kwargs):
            return AIMessage(content="fallback answer")

    chain = (
        ChatPromptTemplate.from_template("Question: {question}")
        | ResilientChatModel(Primary(), Fallback())
        | StrOutputParser()
    )
    assert chain.invoke({"question": "claim"}) == "fallback answer"


def test_groq_model_is_configured_only_when_key_is_available(monkeypatch):
    from knowledgehub.reliability import models

    settings = SimpleNamespace(
        google_api_key="placeholder", groq_api_key=None,
        groq_model="openai/gpt-oss-120b",
    )
    monkeypatch.setattr(models, "get_settings", lambda: settings)
    assert models.get_chat_model().fallback is None
    settings.groq_api_key = "placeholder"
    model = models.get_chat_model()
    assert type(model.primary).__name__ == "ChatGoogleGenerativeAI"
    assert model.fallback.model_name == "openai/gpt-oss-120b"
    assert model.primary.timeout == 12


def test_tool_failure_returns_safe_result(monkeypatch):
    from knowledgehub.agents import tool_calling

    fake_tool = SimpleNamespace(
        args_schema=None,
        invoke=lambda _args: (_ for _ in ()).throw(ValueError("down")),
    )
    monkeypatch.setitem(tool_calling.TOOL_MAP, "get_claim_details", fake_tool)
    assert tool_calling.execute_tool("get_claim_details", {"claim_id": "CLM-1"}) == {
        "ok": False, "error_code": "TOOL_UNAVAILABLE",
    }


def test_invalid_tool_arguments_still_report_validation_error():
    from knowledgehub.agents.tool_calling import execute_tool

    assert execute_tool("get_claim_details", {"claim_id": ""})["error_code"] == "INVALID_ARGUMENTS"


def test_dense_retrieval_failure_uses_keyword_results(monkeypatch):
    from knowledgehub.cache import retrieval_cache

    chunk = {"chunk_id": "one", "text": "policy", "metadata": {}}
    monkeypatch.setattr(retrieval_cache, "dense_search", lambda *_args, **_kwargs: (_ for _ in ()).throw(ValueError("down")))
    monkeypatch.setattr(retrieval_cache, "bm25_search", lambda *_args, **_kwargs: [chunk])
    result = retrieval_cache._cached_search("policy", 1, (), "claims_officer", None, None, None, 1)
    assert result[0]["chunk_id"] == "one"


def test_workflow_claim_tool_failure_stops_assessment_safely(monkeypatch):
    from knowledgehub.workflows import nodes

    monkeypatch.setattr(
        nodes, "get_claim_details",
        lambda _claim_id: (_ for _ in ()).throw(ValueError("database unavailable")),
    )
    result = nodes.load_claim({"claim_id": "CLM-1"})
    assert result == {
        "errors": ["CLAIM_TOOL_UNAVAILABLE"],
        "status": "error",
    }
