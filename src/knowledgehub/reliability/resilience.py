"""Bounded retries, provider fallback, and circuit breaking for sync calls."""

import logging
import queue
import threading
import time
from contextvars import copy_context
from collections.abc import Callable, Iterator

from knowledgehub.reliability.retry import TRANSIENT_ERRORS
from knowledgehub.observability.callbacks import emit_event


logger = logging.getLogger(__name__)


class CircuitOpenError(RuntimeError):
    pass


class CircuitBreaker:
    def __init__(self, threshold: int = 3, cooldown: float = 30.0, clock=time.monotonic):
        self.threshold = threshold
        self.cooldown = cooldown
        self.clock = clock
        self.failures = 0
        self.open_until = 0.0
        self.probe_in_flight = False
        self.lock = threading.Lock()

    def before_call(self):
        with self.lock:
            now = self.clock()
            if self.open_until:
                if now < self.open_until or self.probe_in_flight:
                    raise CircuitOpenError("Circuit is open")
                self.probe_in_flight = True

    def succeeded(self):
        with self.lock:
            self.failures = 0
            self.open_until = 0.0
            self.probe_in_flight = False

    def failed(self):
        with self.lock:
            self.failures += 1
            self.probe_in_flight = False
            if self.failures >= self.threshold:
                self.open_until = self.clock() + self.cooldown
                return True
            return False


_breakers: dict[str, CircuitBreaker] = {}
_breakers_lock = threading.Lock()


def breaker_for(name: str) -> CircuitBreaker:
    with _breakers_lock:
        return _breakers.setdefault(name, CircuitBreaker())


def is_transient(error: Exception) -> bool:
    status = getattr(error, "status_code", None)
    if status is None:
        status = getattr(error, "status", None)
    if status is None:
        status = getattr(error, "code", None)
    if isinstance(error, TRANSIENT_ERRORS) or status in {408, 429, 500, 502, 503, 504}:
        return True
    if getattr(status, "name", None) in {
        "DEADLINE_EXCEEDED", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "INTERNAL",
    }:
        return True
    cause = error.__cause__ or error.__context__
    return cause is not None and cause is not error and is_transient(cause)


def with_timeout(call: Callable, seconds: float):
    """Bound a blocking tool call. A timed out daemon worker may finish later."""
    result = queue.Queue(maxsize=1)
    context = copy_context()

    def worker():
        try:
            result.put((True, context.run(call)))
        except Exception as error:
            result.put((False, error))

    threading.Thread(target=worker, daemon=True).start()
    try:
        succeeded, value = result.get(timeout=seconds)
    except queue.Empty as error:
        raise TimeoutError("Operation timed out") from error
    if not succeeded:
        raise value
    return value


def run_with_recovery(
    primary: Callable, fallback: Callable | None = None, *,
    name: str, attempts: int = 2, backoff: float = 0.25,
    timeout: float | None = None, sleep=time.sleep,
):
    """Retry transient errors, then try fallback. Track each source separately."""
    last_error = None
    for source, call in ((name, primary), (f"{name}:fallback", fallback)):
        if call is None:
            continue
        if source != name:
            emit_event("fallback_start", name=source)
        breaker = breaker_for(source)
        try:
            breaker.before_call()
        except CircuitOpenError as error:
            last_error = error
            emit_event("circuit_open", name=source, error_type=type(error).__name__)
            continue
        for attempt in range(attempts):
            try:
                value = with_timeout(call, timeout) if timeout is not None else call()
                breaker.succeeded()
                if source != name:
                    emit_event("fallback_success", name=source)
                return value
            except Exception as error:
                last_error = error
                emit_event("call_error", name=source, attempt=attempt + 1,
                           error_type=type(error).__name__, transient=is_transient(error))
                if attempt + 1 < attempts and is_transient(error):
                    emit_event("retry_scheduled", name=source, attempt=attempt + 2,
                               delay_ms=round(backoff * (2 ** attempt) * 1000, 2))
                    sleep(backoff * (2 ** attempt))
                    continue
                if breaker.failed():
                    emit_event("circuit_opened", name=source)
                logger.warning("%s failed after %d attempt(s): %s", source, attempt + 1,
                               type(error).__name__)
                break
    raise last_error or RuntimeError("No provider available")


def stream_with_recovery(
    primary: Callable[[], Iterator], fallback: Callable[[], Iterator] | None,
    *, name: str, attempts: int = 2, backoff: float = 0.25, sleep=time.sleep,
) -> Iterator:
    """Switch providers only before emitting the first chunk."""
    last_error = None
    for source, call in ((name, primary), (f"{name}:fallback", fallback)):
        if call is None:
            continue
        if source != name:
            emit_event("fallback_start", name=source)
        breaker = breaker_for(source)
        try:
            breaker.before_call()
        except CircuitOpenError as error:
            last_error = error
            emit_event("circuit_open", name=source, error_type=type(error).__name__)
            continue
        for attempt in range(attempts):
            emitted = False
            try:
                iterator = iter(call())
                first = next(iterator)
                emitted = True
                yield first
                yield from iterator
                breaker.succeeded()
                if source != name:
                    emit_event("fallback_success", name=source)
                return
            except Exception as error:
                last_error = error
                emit_event("call_error", name=source, attempt=attempt + 1,
                           error_type=type(error).__name__, transient=is_transient(error))
                if emitted:
                    if breaker.failed():
                        emit_event("circuit_opened", name=source)
                    raise
                if attempt + 1 < attempts and is_transient(error):
                    emit_event("retry_scheduled", name=source, attempt=attempt + 2,
                               delay_ms=round(backoff * (2 ** attempt) * 1000, 2))
                    sleep(backoff * (2 ** attempt))
                    continue
                if breaker.failed():
                    emit_event("circuit_opened", name=source)
                break
    raise last_error or RuntimeError("No provider available")
