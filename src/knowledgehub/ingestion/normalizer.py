import re

from langchain_core.documents import Document


def normalise_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def normalise_documents(documents: list[Document]) -> list[Document]:
    normalised = []

    for document in documents:
        text = normalise_text(document.page_content)

        if not text:
            continue

        normalised.append(
            Document(
                page_content=text,
                metadata=document.metadata.copy(),
            )
        )

    return normalised