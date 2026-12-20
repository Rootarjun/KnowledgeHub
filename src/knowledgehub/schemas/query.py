from typing import Literal

from pydantic import BaseModel, Field
from datetime import date


SourceType = Literal["policy", "sop", "historical_claim"]


# class KnowledgeQueryRequest(BaseModel):
#     question: str = Field(min_length=1)
#     source_types: list[SourceType] | None = None
#     top_k: int = Field(default=5, ge=1, le=8)
#     session_id: str | None = None
class KnowledgeQueryRequest(BaseModel):
    question: str = Field(min_length=1)
    source_types: list[SourceType] | None = None
    top_k: int = Field(default=5, ge=1, le=8)
    session_id: str | None = None
    department: str | None = None
    effective_date: date | None = None
    version: str | None = None



class RetrievedChunk(BaseModel):
    chunk_id: str
    text: str
    metadata: dict
    rrf_score: float | None = None
    rerank_score: float | None = None


# class KnowledgeQueryResponse(BaseModel):
#     answer: str
#     citations: list[str]
#     retrieved_chunks: list[RetrievedChunk]
#     abstained: bool

class KnowledgeQueryResponse(BaseModel):
    answer: str
    citations: list[str]
    citation_confidence: dict[str, float]
    retrieved_chunks: list[RetrievedChunk]
    abstained: bool
    rewritten_query: str
    applied_filters: dict
