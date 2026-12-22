"""Bounded Gemma compression before the main Q&A model."""

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache

from langchain_google_genai import ChatGoogleGenerativeAI

from knowledgehub.config.settings import get_settings
from knowledgehub.prompts.context_compression import COMPRESSION_PROMPT
from knowledgehub.prompts.rag_answer import RAG_PROMPT
from knowledgehub.security.guardrails import redact_text, safe_chunks
from knowledgehub.reliability.resilience import run_with_recovery
from knowledgehub.observability.logging_config import log_event
from knowledgehub.observability.callbacks import get_callback_handler


@dataclass
class RoutingResult:
    context: str
    input_tokens: int
    final_tokens: int
    compression_passes: int = 0
    gemma_output_tokens: list[int] = field(default_factory=list)


@lru_cache(maxsize=1)
def get_compressor():
    settings = get_settings()
    return ChatGoogleGenerativeAI(
        model=settings.compression_model,
        google_api_key=settings.google_api_key,
        temperature=0,
        max_output_tokens=512,
        request_timeout=30,
        retries=0,
        callbacks=[get_callback_handler()],
    )


def _format_context(chunks):
    return "\n\n".join(
        f"Chunk ID: {chunk['chunk_id']}\nDocument ID: {chunk['metadata']['document_id']}\n"
        f"Source Type: {chunk['metadata']['source_type']}\n"
        f"Page: {chunk['metadata'].get('page', 'N/A')}\n"
        f"Section: {chunk['metadata'].get('section', 'N/A')}\n\n"
        f"Content:\n{chunk['text']}" for chunk in chunks
    )


def _count_prompt_tokens(counter, question, context, format_instructions, history=""):
    messages = RAG_PROMPT.format_messages(
        question=question, context=context, format_instructions=format_instructions,
        history=history,
    )
    if hasattr(counter, "get_num_tokens_from_messages"):
        return counter.get_num_tokens_from_messages(messages)
    return counter.get_num_tokens("\n".join(str(message.content) for message in messages))


def _extract_chunks(raw, originals):
    text = raw.content if isinstance(raw.content, str) else ""
    try:
        data = json.loads(text.strip().removeprefix("```json").removesuffix("```").strip())
    except (ValueError, TypeError):
        return []
    by_id = {chunk["chunk_id"]: chunk for chunk in originals}
    result = []
    for item in data.get("chunks", []):
        if not isinstance(item, dict) or item.get("chunk_id") not in by_id:
            continue
        summary = item.get("summary")
        if isinstance(summary, str) and summary.strip():
            result.append({**by_id[item["chunk_id"]], "text": redact_text(summary.strip())})
    return result


def _trim_locally(chunks, question, counter, format_instructions, threshold, history=""):
    """Keep relevant original sentences if Gemma fails or exhausts its passes."""
    terms = set(re.findall(r"[a-z0-9]+", question.lower()))
    selected = []
    for chunk in chunks:
        sentences = re.split(r"(?<=[.!?])\s+", chunk["text"])
        ranked = sorted(sentences, key=lambda s: len(terms & set(re.findall(r"[a-z0-9]+", s.lower()))), reverse=True)
        selected.append({**chunk, "text": ranked[0]})
    while selected and _count_prompt_tokens(counter, question, _format_context(selected), format_instructions, history) > threshold:
        if len(selected) > 1:
            selected.pop()
        else:
            break
    return selected


def iter_route_context(question, chunks, format_instructions, token_counter, *,
                       threshold=None, compressor=None, max_passes=3, history=""):
    settings = get_settings()
    threshold = threshold or settings.qa_prompt_token_threshold
    chunks = safe_chunks(chunks)
    context = _format_context(chunks)
    initial = _count_prompt_tokens(token_counter, question, context, format_instructions, history)
    log_event("router", "prompt_counted", input_tokens=initial, threshold=threshold)
    yield "status", {"message": f"Prompt size: {initial} / {threshold} tokens"}
    if initial <= threshold:
        yield "status", {"message": "Within limit; sending evidence to Gemini"}
        yield "result", RoutingResult(context, initial, initial)
        return

    yield "status", {"message": "Over limit; routing evidence to Gemma 4"}
    log_event("router", "slm_routed", input_tokens=initial, threshold=threshold)
    model = compressor or get_compressor()
    output_counts = []
    passes = 0
    current = chunks
    for attempt in range(max_passes):
        log_event("router", "slm_pass_start", pass_number=attempt + 1)
        yield "status", {"message": f"Gemma summarization pass {attempt + 1} / {max_passes}"}
        try:
            prompt = COMPRESSION_PROMPT.format_messages(
                question=question, context=_format_context(current),
                target_chars=max(120, 500 // (attempt + 1)),
            )
            response = run_with_recovery(
                lambda: model.invoke(prompt),
                name="gemma-compression", attempts=2, backoff=0.5, timeout=35,
            )
            proposed = _extract_chunks(response, chunks)
            if not proposed:
                log_event("router", "slm_invalid_summary", pass_number=attempt + 1)
                break
            current = proposed
            passes += 1
            usage = getattr(response, "usage_metadata", None) or {}
            output_counts.append(int(usage.get("output_tokens") or 0))
            context = _format_context(current)
            final = _count_prompt_tokens(token_counter, question, context, format_instructions, history)
            log_event("router", "slm_pass_end", pass_number=attempt + 1,
                      output_tokens=output_counts[-1], final_tokens=final)
            yield "status", {"message": f"Gemma output: {output_counts[-1]} tokens; main prompt: {final} / {threshold}"}
            if final <= threshold:
                yield "result", RoutingResult(context, initial, final, passes, output_counts)
                return
        except Exception as error:
            log_event("router", "slm_error", level=40,
                      pass_number=attempt + 1, error_type=type(error).__name__)
            yield "status", {"message": "Gemma unavailable; selecting relevant evidence locally"}
            break

    yield "status", {"message": "Trimming remaining context to fit the limit"}
    current = _trim_locally(current, question, token_counter, format_instructions, threshold, history)
    context = _format_context(current)
    final = _count_prompt_tokens(token_counter, question, context, format_instructions, history)
    if not current or final > threshold:
        log_event("router", "prompt_over_limit", level=40, final_tokens=final, threshold=threshold)
        raise ValueError("Question and prompt instructions exceed the token threshold")
    log_event("router", "local_trim_complete", final_tokens=final, threshold=threshold)
    yield "status", {"message": f"Final prompt: {final} / {threshold} tokens"}
    yield "result", RoutingResult(context, initial, final, passes, output_counts)


def route_context(*args, **kwargs):
    """Synchronous entry point for non-streaming Q&A."""
    return next(value for kind, value in iter_route_context(*args, **kwargs)
                if kind == "result")
