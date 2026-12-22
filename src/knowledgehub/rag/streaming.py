"""Stream retrieval progress and Gemini's answer text."""

import json
import re

from langchain_core.output_parsers import PydanticOutputParser

from knowledgehub.graph.knowledge_graph import expand_query
from knowledgehub.memory.contextualizer import contextualize_query, format_history
from knowledgehub.memory.session_store import add_interaction, get_messages
from knowledgehub.prompts.rag_answer import RAG_PROMPT
from knowledgehub.rag.service import (
    RAGAnswer, claim_tool_answer, format_context, get_llm, question_terms, supported_citations,
)
from knowledgehub.reliability.models import ModelCapacityError
from knowledgehub.retrieval.hybrid import hybrid_search
from knowledgehub.security.filters import get_allowed_access_levels
from knowledgehub.security.guardrails import REFUSAL, redact_text, safe_chunks, validate_question, is_prompt_injection
from knowledgehub.router.context_router import iter_route_context
from knowledgehub.observability.logging_config import log_event


FALLBACK = "Insufficient evidence to answer this question."


def message_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "") for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return ""


def partial_answer(raw: str) -> str:
    """Read the growing answer string from a streamed JSON object."""
    match = re.search(r'"answer"\s*:\s*"', raw)
    if not match:
        return ""
    chars = []
    escaped = False
    index = match.end()
    while index < len(raw):
        char = raw[index]
        if escaped:
            if char == "u":
                if index + 4 >= len(raw):
                    break
                try:
                    chars.append(chr(int(raw[index + 1:index + 5], 16)))
                    index += 5
                    escaped = False
                    continue
                except ValueError:
                    break
            chars.append({"n": "\n", "r": "\r", "t": "\t"}.get(char, char))
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == '"':
            break
        else:
            chars.append(char)
        index += 1
    return "".join(chars)


def answer_question_stream(
    question: str, *, top_k: int = 5, source_types=None, session_id=None,
    user_id=None, role=None, department=None, effective_date=None, version=None,
):
    filters = {
        "role": role,
        "source_types": source_types,
        "department": department,
        "effective_date": effective_date.isoformat() if effective_date else None,
        "version": version,
        "allowed_access_levels": sorted(get_allowed_access_levels(role)),
    }

    def fallback(rewritten):
        return {
            "answer": FALLBACK, "citations": [], "citation_confidence": {},
            "retrieved_chunks": [], "abstained": True,
            "rewritten_query": rewritten, "applied_filters": filters,
        }

    try:
        question = validate_question(question)
    except ValueError:
        result = fallback("")
        result["answer"] = REFUSAL
        yield "result", result
        return

    if not user_id or not get_allowed_access_levels(role):
        yield "result", fallback(question)
        return

    session_key = f"{user_id}:{session_id}" if session_id else None
    if re.search(r"\bCLM-\d+\b", question, re.IGNORECASE):
        yield "status", {"message": "Executing claim lookup and calculation tools"}
        tool_result = claim_tool_answer(question, question, filters)
        if session_key:
            add_interaction(session_key, question, tool_result["answer"])
        if not tool_result["abstained"]:
            for fragment in re.findall(r"\S+\s*|\s+", tool_result["answer"]):
                yield "token", {"text": fragment}
        yield "result", tool_result
        return
    rewritten = question
    yield "status", {"message": "Retrieving information"}
    chunks = safe_chunks(hybrid_search(
        question=expand_query(question), top_k=top_k,
        source_types=source_types, role=role, department=department,
        effective_date=effective_date, version=version,
    ))
    if not chunks:
        result = fallback(question)
        log_event("rag", "answer_end", abstained=True, retrieved_count=0)
        if session_key:
            add_interaction(session_key, question, result["answer"])
        yield "result", result
        return

    if session_key:
        yield "status", {"message": "Understanding your question"}
        rewritten = contextualize_query(question, session_key)
        if rewritten != question:
            yield "status", {"message": "Retrieving information for the follow-up"}
            chunks = safe_chunks(hybrid_search(
                question=expand_query(rewritten), top_k=top_k,
                source_types=source_types, role=role, department=department,
                effective_date=effective_date, version=version,
            ))
    terms = question_terms(rewritten)
    if not chunks or (terms and not any(
        terms & set(re.findall(r"[a-z0-9]+", chunk["text"].lower()))
        for chunk in chunks
    )):
        result = fallback(rewritten)
        if session_key:
            add_interaction(session_key, question, result["answer"])
        yield "result", result
        return

    parser = PydanticOutputParser(pydantic_object=RAGAnswer)
    llm = get_llm()
    instructions = parser.get_format_instructions()
    history = redact_text(format_history(get_messages(session_key))) if session_key else ""
    routed = None
    for kind, value in iter_route_context(question, chunks, instructions, llm.primary, history=history):
        if kind == "status":
            yield "router", value
        else:
            routed = value
    yield "status", {"message": "Writing an answer"}
    prompt = RAG_PROMPT.format_messages(
        question=question, context=routed.context, history=history,
        format_instructions=instructions,
    )
    raw = ""
    try:
        for piece in llm.stream(prompt):
            raw += message_text(piece.content)
            # Hold draft tokens until the complete response passes output checks.
    except ModelCapacityError:
        raise
    except Exception:
        result = fallback(rewritten)
        if session_key:
            add_interaction(session_key, question, result["answer"])
        yield "result", result
        return

    try:
        response = parser.parse(raw)
        confidence = supported_citations(rewritten, response, chunks)
    except (ValueError, json.JSONDecodeError):
        confidence = {}
        response = None

    result = fallback(rewritten) if not response or response.abstained or not confidence or is_prompt_injection(response.answer) else {
        "answer": redact_text(response.answer),
        "citations": list(confidence),
        "citation_confidence": confidence,
        "retrieved_chunks": [chunk for chunk in chunks if chunk["chunk_id"] in confidence],
        "abstained": False,
        "rewritten_query": rewritten,
        "applied_filters": filters,
    }
    if session_key:
        add_interaction(session_key, question, result["answer"])
    log_event("rag", "answer_end", abstained=result["abstained"],
              citation_count=len(result["citations"]), retrieved_count=len(chunks))
    if not result["abstained"]:
        for fragment in re.findall(r"\S+\s*|\s+", result["answer"]):
            yield "token", {"text": fragment}
    yield "result", result
