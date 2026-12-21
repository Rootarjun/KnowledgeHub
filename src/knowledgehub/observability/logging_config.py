"""Metadata-only Python logging for application components."""

import logging
from functools import wraps
from pathlib import Path
from threading import Lock
from time import perf_counter


LOG_DIR = Path(__file__).resolve().parents[3] / "logs"
COMPONENTS = (
    "rag", "llm", "backend", "agent_policy", "agent_evidence",
    "agent_coordinator", "agent_tool", "tools", "guardrails",
    "router", "errors", "callbacks",
)
_lock = Lock()
_configured = False
_fields = {"event", "name", "run_id", "parent_run_id", "thread_id", "evaluation_id",
           "pid", "duration_ms", "streamed_chunks", "input_tokens", "output_tokens",
           "result_count", "reported_error_count", "error_type", "attempt", "delay_ms",
           "transient", "status", "method", "route", "status_code", "role",
           "abstained", "citation_count", "retrieved_count", "threshold", "pass_number",
           "final_tokens", "dropped_count", "entity_count", "reason", "ttft_ms"}


def configure_logging():
    global _configured
    with _lock:
        if _configured:
            return
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        formatter = logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
        error_handler = logging.FileHandler(LOG_DIR / "errors.log", encoding="utf-8")
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(formatter)
        for component in COMPONENTS:
            if component == "errors":
                continue
            logger = logging.getLogger(f"knowledgehub.telemetry.{component}")
            logger.setLevel(logging.INFO)
            logger.propagate = False
            handler = logging.FileHandler(LOG_DIR / f"{component}.log", encoding="utf-8")
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            logger.addHandler(error_handler)
        _configured = True


def log_event(component: str, event: str, *, level=logging.INFO, **fields):
    configure_logging()
    if component not in COMPONENTS or component == "errors":
        component = "callbacks"
    safe = {key: value for key, value in fields.items()
            if key in _fields and value is not None and isinstance(value, (str, int, float, bool))}
    safe["event"] = event
    message = " ".join(f"{key}={str(value)[:120]}" for key, value in safe.items())
    logging.getLogger(f"knowledgehub.telemetry.{component}").log(level, message)


def trace_agent(component: str):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            started = perf_counter()
            log_event(component, "start")
            try:
                result = function(*args, **kwargs)
                log_event(component, "end", duration_ms=round((perf_counter() - started) * 1000, 2))
                return result
            except Exception as error:
                log_event(component, "error", level=logging.ERROR,
                          duration_ms=round((perf_counter() - started) * 1000, 2),
                          error_type=type(error).__name__)
                raise
        return wrapped
    return decorate
