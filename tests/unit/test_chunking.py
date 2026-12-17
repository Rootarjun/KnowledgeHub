from langchain_core.documents import Document

from knowledgehub.ingestion.chunking import chunk_documents
from knowledgehub.ingestion.normalizer import normalise_text
from knowledgehub.schemas.documents import DocumentMetadata


def test_text_normalization():
    text = "Insurance   coverage.\n\n\n\nClaim   processing."

    result = normalise_text(text)

    assert result == "Insurance coverage.\n\nClaim processing."


def test_chunk_creation():
    document = Document(
        page_content="Motor insurance coverage. " * 100,
        metadata={"document_id": "POL-001"},
    )

    chunks = chunk_documents([document])

    assert len(chunks) > 1
    assert all(chunk.page_content for chunk in chunks)


def test_chunk_metadata():
    document = Document(
        page_content="Insurance policy conditions. " * 100,
        metadata={
            "document_id": "POL-001",
            "source_type": "policy",
        },
    )

    chunks = chunk_documents([document])

    for chunk in chunks:
        assert chunk.metadata["document_id"] == "POL-001"
        assert chunk.metadata["source_type"] == "policy"


def test_chunk_ids():
    document = Document(
        page_content="Insurance policy coverage. " * 100,
        metadata={"document_id": "POL-001"},
    )

    chunks = chunk_documents([document])

    for index, chunk in enumerate(chunks):
        assert chunk.metadata["chunk_id"] == f"POL-001-chunk-{index}"


def test_deterministic_chunking():
    document = Document(
        page_content="Insurance policy coverage. " * 100,
        metadata={"document_id": "POL-001"},
    )

    first = chunk_documents([document])
    second = chunk_documents([document])

    assert [chunk.page_content for chunk in first] == [
        chunk.page_content for chunk in second
    ]

    assert [chunk.metadata["chunk_id"] for chunk in first] == [
        chunk.metadata["chunk_id"] for chunk in second
    ]


def test_missing_metadata():
    metadata = {
        "document_id": "POL-001",
        "source_type": "policy",
        "title": "Motor Insurance",
        "version": "1.0",
        "department": "Claims",
        "access_level": "internal",
    }

    try:
        DocumentMetadata.model_validate(metadata)
    except ValueError:
        assert True
    else:
        assert False, "Missing effective_date should be rejected"