from collections import Counter

from knowledgehub.ingestion.loaders import load_documents
from knowledgehub.ingestion.normalizer import normalise_documents
from knowledgehub.ingestion.metadata import validate_metadata
from knowledgehub.ingestion.chunking import chunk_documents
from knowledgehub.ingestion.indexer import (
    index_documents,
    get_ingestion_report,
)


def main():
    documents, loading_errors = load_documents()

    documents = normalise_documents(documents)

    documents, metadata_errors = validate_metadata(documents)

    if not documents:
        print("No valid documents found.")
        print("Errors:", loading_errors + metadata_errors)
        return

    source_counts = Counter(
        document.metadata["source_type"]
        for document in documents
    )

    chunks = chunk_documents(documents)

    indexing_report = index_documents(chunks)

    ingestion_report = get_ingestion_report()

    print("\nDOCUMENT INGESTION REPORT")
    print("-" * 40)

    print("Valid documents:", len(documents))
    print("Documents by source:", dict(source_counts))
    print("Generated chunks:", len(chunks))

    print("\nIndexing Results")
    print("Indexed:", indexing_report["indexed"])
    print("Updated:", indexing_report["updated"])
    print("Skipped:", indexing_report["skipped"])

    print("\nChromaDB")
    print("Stored documents:", ingestion_report["total_documents"])
    print("Stored chunks:", ingestion_report["total_chunks"])
    print("Chunks by source:", ingestion_report["chunks_by_source"])

    errors = (
        loading_errors
        + metadata_errors
        + indexing_report["errors"]
    )

    print("\nErrors:", len(errors))

    for error in errors:
        print(error)


if __name__ == "__main__":
    main()