import hashlib
from collections import Counter

import chromadb
from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from knowledgehub.config.settings import get_settings


def get_vector_store():
    settings = get_settings()

    settings.chroma_directory.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(
        path=str(settings.chroma_directory)
    )

    return client.get_or_create_collection(
        name=settings.collection_name
    )


def get_embedding_model():
    settings = get_settings()

    return GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        google_api_key=settings.google_api_key,
    )


def get_document_hash(chunks: list[Document]) -> str:
    content = "\n".join(chunk.page_content for chunk in chunks)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def reindex_document(
    document_id: str,
    chunks: list[Document],
    collection=None,
    embeddings=None,
) -> str:
    collection = collection if collection is not None else get_vector_store()

    document_chunks = [
        chunk
        for chunk in chunks
        if chunk.metadata["document_id"] == document_id
    ]

    if not document_chunks:
        raise ValueError(f"No chunks found for {document_id}")

    content_hash = get_document_hash(document_chunks)

    existing = collection.get(
        where={"document_id": document_id},
        include=["metadatas"],
    )

    existing_metadata = existing["metadatas"] or []

    if existing_metadata and all(
        metadata.get("content_hash") == content_hash
        for metadata in existing_metadata
    ):
        if len(existing["ids"]) == len(document_chunks):
            return "skipped"

    if embeddings is None:
        embeddings = get_embedding_model()

    vectors = embeddings.embed_documents(
        [chunk.page_content for chunk in document_chunks]
    )

    if len(vectors) != len(document_chunks):
        raise ValueError("Embedding count does not match chunk count")

    ids = []
    metadatas = []
    texts = []

    for chunk in document_chunks:
        metadata = {
            key: value
            for key, value in chunk.metadata.items()
            if value is not None
        }

        metadata["content_hash"] = content_hash

        ids.append(metadata["chunk_id"])
        metadatas.append(metadata)
        texts.append(chunk.page_content)

    collection.upsert(
        ids=ids,
        embeddings=vectors,
        documents=texts,
        metadatas=metadatas,
    )

    obsolete_ids = set(existing["ids"]) - set(ids)

    if obsolete_ids:
        collection.delete(ids=list(obsolete_ids))

    return "updated" if existing["ids"] else "indexed"


def index_documents(chunks: list[Document]) -> dict:
    collection = get_vector_store()
    embeddings = None

    document_ids = list(
        dict.fromkeys(
            chunk.metadata["document_id"]
            for chunk in chunks
        )
    )

    report = {
        "indexed": 0,
        "updated": 0,
        "skipped": 0,
        "errors": [],
    }

    for document_id in document_ids:
        try:
            document_chunks = [
                chunk
                for chunk in chunks
                if chunk.metadata["document_id"] == document_id
            ]

            existing = collection.get(
                where={"document_id": document_id},
                include=["metadatas"],
            )

            content_hash = get_document_hash(document_chunks)

            unchanged = (
                len(existing["ids"]) == len(document_chunks)
                and all(
                    metadata.get("content_hash") == content_hash
                    for metadata in (existing["metadatas"] or [])
                )
            )

            if not unchanged and embeddings is None:
                embeddings = get_embedding_model()

            status = reindex_document(
                document_id,
                document_chunks,
                collection,
                embeddings,
            )

            report[status] += 1

        except Exception as error:
            report["errors"].append({
                "document_id": document_id,
                "reason": str(error),
            })

    report["total_chunks"] = collection.count()

    return report


def get_ingestion_report() -> dict:
    collection = get_vector_store()

    records = collection.get(include=["metadatas"])
    metadata = records["metadatas"] or []

    source_counts = Counter(
        item["source_type"]
        for item in metadata
    )

    document_ids = {
        item["document_id"]
        for item in metadata
    }

    return {
        "total_documents": len(document_ids),
        "total_chunks": collection.count(),
        "chunks_by_source": dict(source_counts),
    }