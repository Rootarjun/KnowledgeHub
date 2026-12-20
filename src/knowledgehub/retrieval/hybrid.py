
from knowledgehub.retrieval.dense import dense_search
from knowledgehub.retrieval.bm25 import bm25_search
from datetime import date
from knowledgehub.cache.retrieval_cache import cached_hybrid_search
from knowledgehub.observability.callbacks import trace_retrieval


def reciprocal_rank_fusion(
    result_lists: list[list[dict]],
    k: int = 60,
    top_k: int = 8,
) -> list[dict]:
    fused = {}

    for results in result_lists:
        for rank, result in enumerate(results, start=1):
            chunk_id = result["chunk_id"]

            if chunk_id not in fused:
                fused[chunk_id] = {
                    "chunk_id": chunk_id,
                    "text": result["text"],
                    "metadata": result["metadata"],
                    "rrf_score": 0.0,
                }

            fused[chunk_id]["rrf_score"] += 1 / (k + rank)

    ranked = sorted(
        fused.values(),
        key=lambda item: (-item["rrf_score"], item["chunk_id"]),
    )

    return ranked[:top_k]



def hybrid_search(
    question: str,
    top_k: int = 8,
    source_types: list[str] | None = None,
    role: str | None = None,
    department: str | None = None,
    effective_date: date | None = None,
    version: str | None = None,
) -> list[dict]:

    return trace_retrieval("hybrid_search", lambda: cached_hybrid_search(
        question=question,
        top_k=top_k,
        source_types=source_types,
        role=role,
        department=department,
        effective_date=effective_date,
        version=version,
    ))
