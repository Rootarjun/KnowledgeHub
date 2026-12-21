from functools import lru_cache

from pydantic import BaseModel, Field
from langchain_core.output_parsers import PydanticOutputParser
from knowledgehub.prompts.relevance_reranking import RELEVANCE_RERANK_PROMPT
from knowledgehub.reliability.models import get_chat_model
from knowledgehub.retrieval.hybrid import hybrid_search
from knowledgehub.security.guardrails import safe_chunks


class RelevanceScore(BaseModel):
    score: int = Field(ge=0, le=10)


@lru_cache(maxsize=1)
def get_reranker():
    return get_chat_model()


def rerank_chunks(
    question: str,
    chunks: list[dict],
    top_k: int = 5,
) -> list[dict]:
    chunks = safe_chunks(chunks)
    if not question.strip() or not chunks or top_k < 1:
        return []

    parser = PydanticOutputParser(
        pydantic_object=RelevanceScore
    )

    prompt = RELEVANCE_RERANK_PROMPT.partial(
        format_instructions=parser.get_format_instructions()
    )

    chain = prompt | get_reranker() | parser

    reranked = []

    for chunk in chunks:
        result = chain.invoke({
            "question": question,
            "passage": chunk["text"],
        })

        reranked.append({
            **chunk,
            "rerank_score": result.score,
        })

    reranked.sort(
        key=lambda item: item["rerank_score"],
        reverse=True,
    )

    return reranked[:top_k]


def hybrid_reranked_search(
    question: str,
    top_k: int = 5,
    source_types: list[str] | None = None,
    role: str | None = None,
    department: str | None = None,
    effective_date=None,
    version: str | None = None,
) -> list[dict]:
    candidates = hybrid_search(
        question=question,
        top_k=8,
        source_types=source_types,
        role=role, department=department,
        effective_date=effective_date, version=version,
    )

    return rerank_chunks(
        question=question,
        chunks=candidates,
        top_k=top_k,
    )
