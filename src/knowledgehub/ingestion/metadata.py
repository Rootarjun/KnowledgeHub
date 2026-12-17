import json

from langchain_core.documents import Document
from pydantic import ValidationError

from knowledgehub.config.settings import get_settings
from knowledgehub.schemas.documents import DocumentMetadata


def load_metadata() -> dict:
    settings = get_settings()
    metadata_path = settings.raw_data_directory / "metadata.json"

    with metadata_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def validate_metadata(
    documents: list[Document],
) -> tuple[list[Document], list[dict]]:
    metadata_records = load_metadata()

    validated = []
    errors = []

    for document in documents:
        filename = document.metadata["filename"]
        record = metadata_records.get(filename)

        if record is None:
            errors.append({
                "filename": filename,
                "reason": "Missing metadata record",
            })
            continue

        try:
            metadata = DocumentMetadata.model_validate(record)

            if metadata.source_type != document.metadata["source_type"]:
                raise ValueError("Source type does not match folder")

            validated.append(
                Document(
                    page_content=document.page_content,
                    metadata={
                        **metadata.model_dump(
                            mode="json",
                            exclude_none=True,
                        ),
                        **{
                            key: value
                            for key, value in document.metadata.items()
                            if key in {"source", "filename", "page"}
                        },
                    },
                )
            )

        except (ValidationError, ValueError) as error:
            errors.append({
                "filename": filename,
                "reason": str(error),
            })

    return validated, errors