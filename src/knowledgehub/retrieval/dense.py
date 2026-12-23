from knowledgehub.ingestion.indexer import (
    get_vector_store,
    get_embedding_model,
)


from datetime import date

from knowledgehub.ingestion.indexer import (
    get_vector_store,
    get_embedding_model,
)
from knowledgehub.security.filters import (
    get_allowed_access_levels,
    is_document_allowed,
)


def dense_search(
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

    if collection.count() == 0:
        return []

    records = collection.get(include=["metadatas"]) #get all records/chunks with metadata

    allowed_ids = {
        chunk_id
        for chunk_id, metadata in zip(
            records["ids"],
            records["metadatas"],
        )
        if is_document_allowed(
            metadata,
            role,
            source_types,
            department,
            effective_date,
            version,
        )
    }

    if not allowed_ids:
        return []

    embedding = get_embedding_model().embed_query(question)

    results = collection.query(
        query_embeddings=[embedding],
        n_results=collection.count(),
        include=["documents", "metadatas", "distances"],
    )

    chunks = []

    for index, chunk_id in enumerate(results["ids"][0]):
        if chunk_id not in allowed_ids:
            continue

        chunks.append({
            "chunk_id": chunk_id,
            "text": results["documents"][0][index],
            "metadata": results["metadatas"][0][index],
            "distance": results["distances"][0][index],
        })

        if len(chunks) == top_k:
            break

    return chunks