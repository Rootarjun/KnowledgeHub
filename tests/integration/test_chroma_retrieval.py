from knowledgehub.ingestion.indexer import (
    get_vector_store,
    get_ingestion_report,
)


def test_collection_exists():
    collection = get_vector_store()

    assert collection.name == "knowledgehub_claims"


def test_collection_not_empty():
    collection = get_vector_store()

    assert collection.count() > 0


def test_document_count():
    report = get_ingestion_report()

    assert report["total_documents"] == 19


def test_chunk_metadata():
    collection = get_vector_store()

    results = collection.get(
        limit=10,
        include=["metadatas"],
    )

    required_fields = {
        "document_id",
        "source_type",
        "title",
        "version",
        "department",
        "access_level",
        "chunk_id",
    }

    for metadata in results["metadatas"]:
        assert required_fields.issubset(metadata.keys())


def test_source_groups():
    collection = get_vector_store()

    for source_type in ["policy", "sop", "historical_claim"]:
        results = collection.get(
            where={"source_type": source_type},
            limit=1,
        )

        assert len(results["ids"]) > 0


def test_persistent_retrieval():
    first_collection = get_vector_store()

    first_results = first_collection.get(
        limit=1,
        include=["documents", "metadatas"],
    )

    chunk_id = first_results["ids"][0]

    second_collection = get_vector_store()

    second_results = second_collection.get(
        ids=[chunk_id],
        include=["documents", "metadatas"],
    )

    assert second_results["ids"] == [chunk_id]

    assert (
        first_results["documents"][0]
        == second_results["documents"][0]
    )

    assert (
        first_results["metadatas"][0]
        == second_results["metadatas"][0]
    )