"""Privacy-conscious callbacks for models, tools, retrieval and graph nodes."""

import logging
import os
import threading
import time
from contextvars import ContextVar
from contextlib import contextmanager
from functools import wraps
from uuid import uuid4

from langchain_core.callbacks import BaseCallbackHandler
from knowledgehub.observability.logging_config import LOG_DIR, log_event


LOG_PATH = LOG_DIR / "callbacks.log"
_thread_id: ContextVar[str | None] = ContextVar("trace_thread_id", default=None)
_evaluation_id: ContextVar[str | None] = ContextVar("evaluation_id", default=None)
_logger = logging.getLogger(__name__)


def emit_event(event: str, **fields) -> None:
    """Log one metadata-only event to its component file."""
    record = {"pid": os.getpid()}
    thread_id = _thread_id.get()
    if thread_id:
        record["thread_id"] = thread_id
    evaluation_id = _evaluation_id.get()
    if evaluation_id:
        record["evaluation_id"] = evaluation_id
    record.update({key: value for key, value in fields.items() if value is not None})
    name = str(record.get("name", ""))
    if event.startswith("llm_") or "gemini" in name or "groq" in name:
        component = "llm"
    elif "gemma" in name:
        component = "router"
    elif event.startswith("retriever_") or "retrieval" in name:
        component = "rag"
    elif event.startswith("tool_") or name.startswith("tool:"):
        component = "tools"
    elif event.startswith("node_"):
        component = {
            "policy_specialist": "agent_policy",
            "evidence_specialist": "agent_evidence",
            "assessment_coordinator": "agent_coordinator",
        }.get(name, "callbacks")
    else:
        component = "callbacks"
    log_event(component, event, level=logging.ERROR if "error" in event else logging.INFO,
              **record)


@contextmanager
def evaluation_trace(evaluation_id: str):
    token = _evaluation_id.set(evaluation_id)
    try:
        yield
    finally:
        _evaluation_id.reset(token)


class ObservabilityCallbackHandler(BaseCallbackHandler):
    """LangChain lifecycle callbacks. Inputs and outputs are deliberately omitted."""

    def __init__(self):
        self._starts: dict[str, float] = {}
        self._tokens: dict[str, int] = {}
        self._first_tokens: dict[str, float] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _name(serialized):
        if not isinstance(serialized, dict):
            return "unknown"
        identifier = serialized.get("id") or []
        return serialized.get("name") or (identifier[-1] if identifier else "unknown")

    def _start(self, kind, serialized, run_id, parent_run_id):
        run = str(run_id)
        with self._lock:
            self._starts[run] = time.perf_counter()
            if kind == "llm":
                self._tokens[run] = 0
        emit_event(f"{kind}_start", run_id=run, parent_run_id=str(parent_run_id) if parent_run_id else None,
                   name=self._name(serialized))

    def _finish(self, kind, run_id, parent_run_id, error=None, **fields):
        run = str(run_id)
        with self._lock:
            started = self._starts.pop(run, None)
            tokens = self._tokens.pop(run, None)
            first_token = self._first_tokens.pop(run, None)
        emit_event(f"{kind}_{'error' if error else 'end'}", run_id=run,
                   parent_run_id=str(parent_run_id) if parent_run_id else None,
                   duration_ms=round((time.perf_counter() - started) * 1000, 2) if started else None,
                   error_type=type(error).__name__ if error else None,
                   ttft_ms=round((first_token - started) * 1000, 2)
                   if kind == "llm" and first_token and started else None,
                   streamed_chunks=tokens if tokens else None, **fields)

    def on_chat_model_start(self, serialized, messages, *, run_id, parent_run_id=None, **kwargs):
        self._start("llm", serialized, run_id, parent_run_id)

    def on_llm_start(self, serialized, prompts, *, run_id, parent_run_id=None, **kwargs):
        self._start("llm", serialized, run_id, parent_run_id)

    def on_llm_new_token(self, token, *, run_id, **kwargs):
        with self._lock:
            run = str(run_id)
            self._tokens[run] = self._tokens.get(run, 0) + 1
            self._first_tokens.setdefault(run, time.perf_counter())

    def on_llm_end(self, response, *, run_id, parent_run_id=None, **kwargs):
        usage = (getattr(response, "llm_output", None) or {}).get("token_usage") or {}
        if not usage:
            generations = getattr(response, "generations", None) or []
            first = generations[0][0] if generations and generations[0] else None
            message = getattr(first, "message", None)
            usage = getattr(message, "usage_metadata", None) or {}
        self._finish("llm", run_id, parent_run_id,
                     input_tokens=usage.get("prompt_tokens", usage.get("input_tokens")),
                     output_tokens=usage.get("completion_tokens", usage.get("output_tokens")))

    def on_llm_error(self, error, *, run_id, parent_run_id=None, **kwargs):
        self._finish("llm", run_id, parent_run_id, error=error)

    def on_tool_start(self, serialized, input_str, *, run_id, parent_run_id=None, **kwargs):
        self._start("tool", serialized, run_id, parent_run_id)

    def on_tool_end(self, output, *, run_id, parent_run_id=None, **kwargs):
        self._finish("tool", run_id, parent_run_id)

    def on_tool_error(self, error, *, run_id, parent_run_id=None, **kwargs):
        self._finish("tool", run_id, parent_run_id, error=error)

    def on_retriever_start(self, serialized, query, *, run_id, parent_run_id=None, **kwargs):
        self._start("retriever", serialized, run_id, parent_run_id)

    def on_retriever_end(self, documents, *, run_id, parent_run_id=None, **kwargs):
        self._finish("retriever", run_id, parent_run_id, result_count=len(documents))

    def on_retriever_error(self, error, *, run_id, parent_run_id=None, **kwargs):
        self._finish("retriever", run_id, parent_run_id, error=error)

    def on_chain_start(self, serialized, inputs, *, run_id, parent_run_id=None, **kwargs):
        self._start("chain", serialized, run_id, parent_run_id)

    def on_chain_end(self, outputs, *, run_id, parent_run_id=None, **kwargs):
        self._finish("chain", run_id, parent_run_id)

    def on_chain_error(self, error, *, run_id, parent_run_id=None, **kwargs):
        self._finish("chain", run_id, parent_run_id, error=error)

    def on_retry(self, retry_state, *, run_id, parent_run_id=None, **kwargs):
        emit_event("retry", run_id=str(run_id), parent_run_id=str(parent_run_id) if parent_run_id else None)


_handler = ObservabilityCallbackHandler()


def get_callback_handler() -> ObservabilityCallbackHandler:
    return _handler


def trace_retrieval(name, call):
    """Trace custom retrievers that do not expose LangChain callbacks."""
    run_id = str(uuid4())
    started = time.perf_counter()
    emit_event("retriever_start", run_id=run_id, name=name)
    try:
        results = call()
    except Exception as error:
        emit_event("retriever_error", run_id=run_id, name=name,
                   duration_ms=round((time.perf_counter() - started) * 1000, 2),
                   error_type=type(error).__name__)
        raise
    emit_event("retriever_end", run_id=run_id, name=name,
               duration_ms=round((time.perf_counter() - started) * 1000, 2),
               result_count=len(results))
    return results


def trace_node(name, node):
    """Wrap a LangGraph node while preserving its return value and exceptions."""
    @wraps(node)
    def wrapped(state, *args, **kwargs):
        thread_token = _thread_id.set(state.get("thread_id") if isinstance(state, dict) else None)
        run_id = str(uuid4())
        started = time.perf_counter()
        emit_event("node_start", run_id=run_id, name=name)
        try:
            result = node(state, *args, **kwargs)
            reported_errors = result.get("errors") if isinstance(result, dict) else None
            emit_event("node_end", run_id=run_id, name=name,
                       duration_ms=round((time.perf_counter() - started) * 1000, 2),
                       reported_error_count=len(reported_errors) if isinstance(reported_errors, list) else None)
            return result
        except Exception as error:
            emit_event("node_error", run_id=run_id, name=name,
                       duration_ms=round((time.perf_counter() - started) * 1000, 2),
                       error_type=type(error).__name__)
            raise
        finally:
            _thread_id.reset(thread_token)
    return wrapped
