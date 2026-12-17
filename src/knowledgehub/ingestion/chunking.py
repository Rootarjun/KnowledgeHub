from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from knowledgehub.config.settings import get_settings


def chunk_documents(documents: list[Document]) -> list[Document]:
    settings = get_settings()

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks = splitter.split_documents(documents)

    chunk_counts = {}

    for chunk in chunks:
        document_id = chunk.metadata["document_id"]

        index = chunk_counts.get(document_id, 0)
        chunk.metadata["chunk_id"] = f"{document_id}-chunk-{index}"

        chunk_counts[document_id] = index + 1

    return chunks