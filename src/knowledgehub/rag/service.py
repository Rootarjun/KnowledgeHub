from functools import lru_cache
import re

from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field

from knowledgehub.reliability.models import get_chat_model
from knowledgehub.reliability.models import ModelCapacityError
from knowledgehub.prompts.rag_answer import RAG_PROMPT
from knowledgehub.retrieval.reranker import hybrid_reranked_search
from knowledgehub.retrieval.hybrid import hybrid_search
from datetime import date

from knowledgehub.memory.contextualizer import contextualize_query, format_history
from knowledgehub.memory.session_store import add_interaction, get_messages
from knowledgehub.graph.knowledge_graph import expand_query
from knowledgehub.security.filters import get_allowed_access_levels
from knowledgehub.security.guardrails import REFUSAL, redact_text, safe_chunks, validate_question, is_prompt_injection
from knowledgehub.router.context_router import route_context
from knowledgehub.observability.logging_config import log_event
from knowledgehub.agents.tool_calling import review_claim


class RAGAnswer(BaseModel):
    answer: str
    citations: list[str] = Field(default_factory=list)
    citation_confidence: dict[str, float] = Field(default_factory=dict)
    abstained: bool


MIN_CITATION_CONFIDENCE = 0.75
QUESTION_STOPWORDS = {
    "a", "an", "and", "are", "can", "do", "does", "for", "how", "in",
    "is", "of", "on", "or", "the", "to", "under", "what", "when",
    "where", "which", "who", "why", "with", "you", "your", "this",
    "that", "from", "about", "please", "tell", "me", "its", "it",
}

CLAIM_ID_PATTERN = re.compile(r"\bCLM-\d+\b", re.IGNORECASE)


def format_claim_tool_results(results: list[dict]) -> str:
    """Turn verified tool values into prose without exposing serialized data."""
    lines = []
    for item in results:
        value = item.get("result", {})
        if not isinstance(value, dict) or value.get("ok") is not True:
            continue
        if item.get("tool") == "get_claim_details":
            claim = value.get("claim", {})
            lines.extend([
                f"Claim {claim.get('claim_id', '')}",
                f"Status: {str(claim.get('claim_status', 'unknown')).replace('_', ' ')}",
                f"Incident date: {claim.get('incident_date', 'unknown')}",
                f"Vehicle: {str(claim.get('vehicle_type', 'unknown')).replace('_', ' ')}",
                f"Damage: {str(claim.get('damage_type', 'unknown')).replace('_', ' ')}",
                f"Severity: {str(claim.get('severity', 'unknown')).replace('_', ' ')}",
            ])
        elif item.get("tool") == "lookup_policy_coverage":
            lines.append(f"Coverage result: {str(value.get('coverage_result', 'unknown')).replace('_', ' ')}")
            if value.get("explanation"):
                lines.append(f"Coverage explanation: {value['explanation']}")
        elif item.get("tool") == "calculate_repair_estimate":
            currency = value.get("currency", "INR")
            lines.append(f"Indicative repair estimate: {currency} {value['total']:,.2f}")
            for part, amount in value.get("line_items", {}).items():
                lines.append(f"{part.replace('_', ' ').title()}: {currency} {amount:,.2f}")
            lines.extend([
                f"Parts total: {currency} {value['parts_total']:,.2f}",
                f"Labour: {value['labour_hours']} hours x {currency} {value['labour_rate']:,.2f} = {currency} {value['labour_total']:,.2f}",
                f"Severity multiplier: {value['severity_multiplier']}",
                f"Tax: {currency} {value['tax']:,.2f}",
            ])
    return redact_text("\n".join(lines)) if lines else ""


def claim_tool_answer(question: str, rewritten_query: str, applied_filters: dict) -> dict | None:
    """Use the existing claim tools for explicit claim questions."""
    if not CLAIM_ID_PATTERN.search(question):
        return None
    try:
        tool_response = review_claim(question)
        results = tool_response.get("tool_results", [])
        answer = format_claim_tool_results(results)
        supported = bool(answer)
        if not supported:
            answer = "Insufficient evidence to answer this question."
        if is_prompt_injection(answer):
            supported = False
            answer = "Insufficient evidence to answer this question."
    except ModelCapacityError:
        raise
    except Exception:
        supported = False
        answer = "Claim tools are currently unavailable. Please try again."
    return {
        "answer": answer, "citations": [], "citation_confidence": {},
        "retrieved_chunks": [], "abstained": not supported,
        "rewritten_query": rewritten_query, "applied_filters": applied_filters,
    }


def question_terms(question: str) -> set[str]:
    return {
        term for term in re.findall(r"[a-z0-9]+", question.lower())
        if len(term) > 2 and term not in QUESTION_STOPWORDS
    }


def supported_citations(question: str, response: RAGAnswer, chunks: list[dict]) -> dict[str, float]:
    """Keep only cited chunks with direct topic overlap and high model confidence."""
    by_id = {chunk["chunk_id"]: chunk for chunk in chunks}
    terms = question_terms(question)
    supported = {}
    for citation in response.citations:
        chunk = by_id.get(citation)
        score = response.citation_confidence.get(citation)
        if chunk is None or score is None or not 0 <= score <= 1:
            continue
        chunk_terms = set(re.findall(r"[a-z0-9]+", chunk["text"].lower()))
        if score >= MIN_CITATION_CONFIDENCE and (not terms or terms & chunk_terms):
            supported[citation] = score
    return supported


@lru_cache(maxsize=1)
def get_llm():
    return get_chat_model()


def format_context(chunks: list[dict]) -> str:
    sections = []

    for chunk in chunks:
        metadata = chunk["metadata"]

        sections.append(
            f"""
Chunk ID: {chunk["chunk_id"]}
Document ID: {metadata["document_id"]}
Source Type: {metadata["source_type"]}
Page: {metadata.get("page", "N/A")}
Section: {metadata.get("section", "N/A")}

Content:
{chunk["text"]}
"""
        )

    return "\n\n".join(sections)


# def answer_question(
#     question: str,
#     top_k: int = 5,
#     source_types: list[str] | None = None,
# ) -> dict:
#     chunks = hybrid_search(
#         question=question,
#         top_k=top_k,
#         source_types=source_types,
#     )

#     if not chunks:
#         return {
#             "answer": "Insufficient evidence to answer this question.",
#             "citations": [],
#             "retrieved_chunks": [],
#             "abstained": True,
#         }

#     parser = PydanticOutputParser(
#         pydantic_object=RAGAnswer
#     )

#     chain = RAG_PROMPT | get_llm() | parser

#     result = chain.invoke({
#         "question": question,
#         "context": format_context(chunks),
#         "format_instructions": parser.get_format_instructions(),
#     })

#     valid_chunk_ids = {
#         chunk["chunk_id"]
#         for chunk in chunks
#     }

#     citations = [
#         citation
#         for citation in result.citations
#         if citation in valid_chunk_ids
#     ]

#     if result.abstained or not citations:
#         return {
#             "answer": "Insufficient evidence to answer this question.",
#             "citations": [],
#             "retrieved_chunks": chunks,
#             "abstained": True,
#         }

#     return {
#         "answer": result.answer,
#         "citations": citations,
#         "retrieved_chunks": chunks,
#         "abstained": False,
#     }
def generate_rag_answer(chain, inputs):
    return chain.invoke(inputs)
def answer_question(
    question: str,
    top_k: int = 5,
    source_types: list[str] | None = None,
    session_id: str | None = None,
    user_id: str | None = None,
    role: str | None = None,
    department: str | None = None,
    effective_date: date | None = None,
    version: str | None = None,
) -> dict:
    applied_filters = {
        "role": role,
        "source_types": source_types,
        "department": department,
        "effective_date": effective_date.isoformat() if effective_date else None,
        "version": version,
        "allowed_access_levels": sorted(get_allowed_access_levels(role)),
    }

    def abstain(rewritten_query, chunks=None):
        return {
            "answer": "Insufficient evidence to answer this question.",
            "citations": [],
            "citation_confidence": {},
            "retrieved_chunks": [],
            "abstained": True,
            "rewritten_query": rewritten_query,
            "applied_filters": applied_filters,
        }

    try:
        question = validate_question(question)
    except ValueError:
        result = abstain("")
        result["answer"] = REFUSAL
        return result

    # if not user_id or not get_allowed_access_levels(role):
    #     return abstain(question)
    if not user_id or not get_allowed_access_levels(role):
        log_event("rag", "access_denied")
        return abstain(question)

    session_key = f"{user_id}:{session_id}" if session_id else None
    tool_result = claim_tool_answer(question, question, applied_filters)
    if tool_result is not None:
        if session_key:
            add_interaction(session_key, question, tool_result["answer"])
        return tool_result
    chunks = safe_chunks(hybrid_reranked_search(
        question=expand_query(question),
        top_k=top_k,
        source_types=source_types,
        role=role,
        department=department,
        effective_date=effective_date,
        version=version,
    ))

    rewritten_query = question
    if chunks and session_key:
        rewritten_query = contextualize_query(question, session_key)
        if rewritten_query != question:
            chunks = safe_chunks(hybrid_reranked_search(
                question=expand_query(rewritten_query), top_k=top_k,
                source_types=source_types, role=role,
                department=department, effective_date=effective_date,
                version=version,
            ))

    if not chunks:
        result = abstain(rewritten_query)
    else:
        parser = PydanticOutputParser(
            pydantic_object=RAGAnswer
        )

        llm = get_llm()
        instructions = parser.get_format_instructions()
        history = redact_text(format_history(get_messages(session_key))) if session_key else ""
        routed = route_context(question, chunks, instructions, llm.primary, history=history)
        chain = RAG_PROMPT | llm | parser

        # response = chain.invoke({
        #     "question": question,
        #     "context": format_context(chunks),
        #     "format_instructions": parser.get_format_instructions(),
        # })
        try:
            response = generate_rag_answer(
            chain,
            {
                "question": question,
                "context": routed.context,
                "history": history,
                "format_instructions": instructions,
            },
        )

        except ModelCapacityError:
            raise
        except Exception:
             return {
            "answer": (
            "Answer generation is currently unavailable. "
            "Relevant documents were retrieved successfully, "
            "but no AI-generated answer could be produced."
        ),
        "citations": [],
        "citation_confidence": {},
        "retrieved_chunks": [],
        "abstained": True,
        "rewritten_query": rewritten_query,
        "applied_filters": applied_filters,
    }

        confidence = supported_citations(rewritten_query, response, chunks)

        if response.abstained or not confidence or is_prompt_injection(response.answer):
            result = abstain(rewritten_query, chunks)
        else:
            result = {
                "answer": redact_text(response.answer),
                "citations": list(confidence),
                "citation_confidence": confidence,
                "retrieved_chunks": [chunk for chunk in chunks if chunk["chunk_id"] in confidence],
                "abstained": False,
                "rewritten_query": rewritten_query,
                "applied_filters": applied_filters,
            }

    if session_key:
        add_interaction(
            session_key,
            question,
            result["answer"],
        )

    log_event("rag", "answer_end", abstained=result["abstained"],
              citation_count=len(result["citations"]), retrieved_count=len(chunks))
    return result
