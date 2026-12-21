"""Gemini chat with optional Groq fallback."""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore

from langchain_core.runnables import Runnable
from langchain_google_genai import ChatGoogleGenerativeAI

from knowledgehub.config.settings import get_settings
from knowledgehub.observability.callbacks import get_callback_handler
from knowledgehub.reliability.resilience import run_with_recovery, stream_with_recovery


MAX_ACTIVE_LLM_CALLS = 10
_model_slots = BoundedSemaphore(MAX_ACTIVE_LLM_CALLS)


class ModelCapacityError(RuntimeError):
    """All chat-model slots are occupied; callers should retry later."""


@contextmanager
def model_slot():
    if not _model_slots.acquire(blocking=False):
        raise ModelCapacityError("All 10 chat-model slots are busy")
    try:
        yield
    finally:
        _model_slots.release()


class ResilientChatModel(Runnable):
    def __init__(self, primary, fallback=None):
        self.primary = primary
        self.fallback = fallback

    def invoke(self, input, config=None, **kwargs):
        with model_slot():
            return run_with_recovery(
                lambda: self.primary.invoke(input, config=config, **kwargs),
                (lambda: self.fallback.invoke(input, config=config, **kwargs)) if self.fallback else None,
                name="gemini-chat",
            )

    def stream(self, input, config=None, **kwargs) -> Iterator:
        with model_slot():
            yield from stream_with_recovery(
                lambda: self.primary.stream(input, config=config, **kwargs),
                (lambda: self.fallback.stream(input, config=config, **kwargs)) if self.fallback else None,
                name="gemini-chat",
            )

    def bind_tools(self, tools):
        return ResilientChatModel(
            self.primary.bind_tools(tools),
            self.fallback.bind_tools(tools) if self.fallback else None,
        )


def get_chat_model() -> ResilientChatModel:
    settings = get_settings()
    primary = ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite", google_api_key=settings.google_api_key,
        temperature=0, request_timeout=12, retries=0,
        callbacks=[get_callback_handler()],
    )
    fallback = None
    if settings.groq_api_key:
        from langchain_groq import ChatGroq

        fallback = ChatGroq(
            model=settings.groq_model, api_key=settings.groq_api_key,
            temperature=0, timeout=12, max_retries=0,
            callbacks=[get_callback_handler()],
        )
    return ResilientChatModel(primary, fallback)
