from copy import deepcopy
from functools import lru_cache
from time import monotonic

from knowledgehub.retrieval.dense import dense_search
from knowledgehub.retrieval.bm25 import bm25_search
from knowledgehub.reliability.resilience import run_with_recovery


CACHE_TTL = 300


def reciprocal_rank_fusion(result_lists, k=60, top_k=8):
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
        key=lambda item: item["rrf_score"],
        reverse=True,
    )

    return ranked[:top_k]


@lru_cache(maxsize=128)
def _cached_search(
    question,
    top_k,
    source_types,
    role,
    department,
    effective_date,
    version,
    time_bucket,
):
    filters = {
        "source_types": list(source_types) if source_types else None,
        "role": role,
        "department": department,
        "effective_date": effective_date,
        "version": version,
    }

    dense_results = run_with_recovery(
        lambda: dense_search(question, top_k=8, **filters),
        lambda: [], name="retrieval:dense", timeout=8,
    )

    bm25_results = run_with_recovery(
        lambda: bm25_search(question, top_k=8, **filters),
        lambda: [], name="retrieval:bm25", timeout=8,
    )

    return reciprocal_rank_fusion(
        [dense_results, bm25_results],
        top_k=top_k,
    )


def cached_hybrid_search(
    question,
    top_k=8,
    source_types=None,
    role=None,
    department=None,
    effective_date=None,
    version=None,
):
    if not question.strip() or top_k < 1:
        return []

    if role not in {"claims_officer", "claims_reviewer"}:
        return []

    results = _cached_search(
        question,
        top_k,
        tuple(sorted(source_types)) if source_types else (),
        role,
        department,
        effective_date,
        version,
        int(monotonic() // CACHE_TTL),
    )

    return deepcopy(results)


def clear_retrieval_cache():
    _cached_search.cache_clear()


def get_cache_info():
    return _cached_search.cache_info()
