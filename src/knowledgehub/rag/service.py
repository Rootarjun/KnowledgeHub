from functools import lru_cache

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field

from knowledgehub.config.settings import get_settings
from knowledgehub.rag.prompts import RAG_PROMPT
from knowledgehub.retrieval.reranker import hybrid_reranked_search
from knowledgehub.retrieval.hybrid import hybrid_search
from knowledgehub.reliability.retry import (
    retry_on_failure,
    TRANSIENT_ERRORS,
)
from datetime import date

from knowledgehub.memory.contextualizer import contextualize_query
from knowledgehub.memory.session_store import add_interaction
from knowledgehub.graph.knowledge_graph import expand_query
from knowledgehub.security.filters import get_allowed_access_levels


class RAGAnswer(BaseModel):
    answer: str
    citations: list[str] = Field(default_factory=list)
    abstained: bool


@lru_cache(maxsize=1)
def get_llm():
    settings = get_settings()

    return ChatGoogleGenerativeAI(
        model="gemini-3.5-flash",
        google_api_key=settings.google_api_key,
        temperature=0,
    )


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
@retry_on_failure(max_retries=2, delay=1)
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
            "retrieved_chunks": chunks or [],
            "abstained": True,
            "rewritten_query": rewritten_query,
            "applied_filters": applied_filters,
        }

    if not question.strip():
        raise ValueError("Question cannot be empty")

    # if not user_id or not get_allowed_access_levels(role):
    #     return abstain(question)
    if not user_id or not get_allowed_access_levels(role):
        print("Access denied before retrieval")
        return abstain(question)

    session_key = f"{user_id}:{session_id}" if session_id else None

    rewritten_query = (
        contextualize_query(question, session_key)
        if session_key
        else question
    )

    retrieval_query = expand_query(rewritten_query)

    chunks = hybrid_search(
        question=retrieval_query,
        top_k=top_k,
        source_types=source_types,
        role=role,
        department=department,
        effective_date=effective_date,
        version=version,
    )

    if not chunks:
        result = abstain(rewritten_query)
    else:
        parser = PydanticOutputParser(
            pydantic_object=RAGAnswer
        )

        chain = RAG_PROMPT | get_llm() | parser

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
                "context": format_context(chunks),
                "format_instructions": parser.get_format_instructions(),
            },
        )

        except TRANSIENT_ERRORS:
             return {
            "answer": (
            "Gemini answer generation is currently unavailable. "
            "Relevant documents were retrieved successfully, "
            "but no AI-generated answer could be produced."
        ),
        "citations": list(dict.fromkeys(
            chunk["chunk_id"]
            for chunk in chunks
        )),
        "retrieved_chunks": chunks,
        "abstained": True,
        "rewritten_query": rewritten_query,
        "applied_filters": applied_filters,
    }

        valid_ids = {
            chunk["chunk_id"]
            for chunk in chunks
        }

        citations = [
            citation
            for citation in response.citations
            if citation in valid_ids
        ]

        if response.abstained or not citations:
            result = abstain(rewritten_query, chunks)
        else:
            result = {
                "answer": response.answer,
                "citations": citations,
                "retrieved_chunks": chunks,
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

    return result