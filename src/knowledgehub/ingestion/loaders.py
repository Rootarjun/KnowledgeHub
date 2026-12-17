from pathlib import Path

from docx import Document as WordDocument
from langchain_core.documents import Document
from pypdf import PdfReader

from knowledgehub.config.settings import get_settings


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}

SOURCE_FOLDERS = {
    "policies": "policy",
    "sops": "sop",
    "historical_claims": "historical_claim",
}


def load_pdf(path: Path) -> list[Document]:
    reader = PdfReader(path)
    documents = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text()

        if text and text.strip():
            documents.append(
                Document(
                    page_content=text,
                    metadata={"page": page_number},
                )
            )

    return documents


def load_docx(path: Path) -> list[Document]:
    document = WordDocument(path)

    text = "\n".join(
        paragraph.text
        for paragraph in document.paragraphs
        if paragraph.text.strip()
    )

    return [Document(page_content=text)] if text.strip() else []


def load_text(path: Path) -> list[Document]:
    text = path.read_text(encoding="utf-8-sig")

    return [Document(page_content=text)] if text.strip() else []


def load_file(path: Path) -> list[Document]:
    extension = path.suffix.lower()

    if extension == ".pdf":
        return load_pdf(path)

    if extension == ".docx":
        return load_docx(path)

    if extension in {".txt", ".md"}:
        return load_text(path)

    raise ValueError(f"Unsupported file format: {path.name}")


def load_documents() -> tuple[list[Document], list[dict]]:
    settings = get_settings()

    documents = []
    errors = []

    for folder_name, source_type in SOURCE_FOLDERS.items():
        folder = settings.raw_data_directory / folder_name

        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.suffix.lower() == ".txt":
                
                continue


            if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                errors.append({
                    "filename": path.name,
                    "reason": "Unsupported file format",
                })
                continue

            try:
                loaded_documents = load_file(path)

                if not loaded_documents:
                    raise ValueError("Empty or unreadable document")

                for document in loaded_documents:
                    document.metadata.update({
                        "source": str(path),
                        "source_type": source_type,
                        "filename": path.name,
                    })

                documents.extend(loaded_documents)

            except Exception as error:
                errors.append({
                    "filename": path.name,
                    "reason": str(error),
                })

    return documents, errors