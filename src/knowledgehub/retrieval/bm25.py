# import re

# from rank_bm25 import BM25Okapi

# from knowledgehub.ingestion.indexer import get_vector_store


# def tokenize(text: str) -> list[str]:
#     return re.findall(r"\b\w+\b", text.lower())


# def bm25_search(
#     question: str,
#     top_k: int = 8,
#     source_types: list[str] | None = None,
# ) -> list[dict]:
#     if not question.strip() or top_k < 1:
#         return []

#     collection = get_vector_store()

#     records = collection.get(
#         include=["documents", "metadatas"]
#     )

#     chunks = []

#     for index, chunk_id in enumerate(records["ids"]):
#         metadata = records["metadatas"][index]

#         if source_types and metadata["source_type"] not in source_types:
#             continue

#         chunks.append({
#             "chunk_id": chunk_id,
#             "text": records["documents"][index],
#             "metadata": metadata,
#         })

#     if not chunks:
#         return []

#     tokenized_corpus = [
#         tokenize(chunk["text"])
#         for chunk in chunks
#     ]

#     bm25 = BM25Okapi(tokenized_corpus)

#     scores = bm25.get_scores(tokenize(question))

#     ranked_indices = sorted(
#         range(len(scores)),
#         key=lambda index: scores[index],
#         reverse=True,
#     )[:top_k]

#     results = []

#     for index in ranked_indices:
#         results.append({
#             **chunks[index],
#             "score": float(scores[index]),
#         })

#     return results
import re
from datetime import date

from rank_bm25 import BM25Okapi

from knowledgehub.ingestion.indexer import get_vector_store
from knowledgehub.security.filters import (
    get_allowed_access_levels,
    is_document_allowed,
)


def tokenize(text: str) -> list[str]:
    return re.findall(r"\b\w+\b", text.lower())


def bm25_search(
    question: str,
    top_k: int = 8,
    source_types: list[str] | None = None,
    role: str | None = None,
    department: str | None = None,
    effective_date: date | None = None,
    version: str | None = None,
) -> list[dict]:
    if not question.strip() or top_k < 1:
        return []

    if not get_allowed_access_levels(role):
        return []

    collection = get_vector_store()

    records = collection.get(
        include=["documents", "metadatas"]
    )

    chunks = []

    for index, chunk_id in enumerate(records["ids"]):
        metadata = records["metadatas"][index]

        if not is_document_allowed(
            metadata,
            role,
            source_types,
            department,
            effective_date,
            version,
        ):
            continue

        chunks.append({
            "chunk_id": chunk_id,
            "text": records["documents"][index],
            "metadata": metadata,
        })

    if not chunks:
        return []

    corpus = [
        tokenize(chunk["text"])
        for chunk in chunks
    ]

    bm25 = BM25Okapi(corpus)

    scores = bm25.get_scores(tokenize(question))

    ranked_indices = sorted(
        range(len(scores)),
        key=lambda index: scores[index],
        reverse=True,
    )[:top_k]

    return [
        {
            **chunks[index],
            "score": float(scores[index]),
        }
        for index in ranked_indices
    ]