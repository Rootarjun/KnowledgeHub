from functools import lru_cache

from pydantic import BaseModel, Field
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI

from knowledgehub.config.settings import get_settings
from knowledgehub.retrieval.hybrid import hybrid_search


class RelevanceScore(BaseModel):
    score: int = Field(ge=0, le=10)


@lru_cache(maxsize=1)
def get_reranker():
    settings = get_settings()

    return ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite",
        google_api_key=settings.google_api_key,
        temperature=0,
    )


def rerank_chunks(
    question: str,
    chunks: list[dict],
    top_k: int = 5,
) -> list[dict]:
    if not question.strip() or not chunks or top_k < 1:
        return []

    parser = PydanticOutputParser(
        pydantic_object=RelevanceScore
    )

    prompt = PromptTemplate(
        template="""
Evaluate how relevant the passage is to the question.

Give a relevance score from 0 to 10.

Question:
{question}

Passage:
{passage}

{format_instructions}
""",
        input_variables=["question", "passage"],
        partial_variables={
            "format_instructions": parser.get_format_instructions()
        },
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
) -> list[dict]:
    candidates = hybrid_search(
        question=question,
        top_k=8,
        source_types=source_types,
    )

    return rerank_chunks(
        question=question,
        chunks=candidates,
        top_k=top_k,
    )