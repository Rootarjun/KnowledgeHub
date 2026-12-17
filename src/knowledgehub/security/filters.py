from datetime import date


ROLE_PERMISSIONS = {
    "claims_officer": {"shared", "claims_officer"},
    "claims_reviewer": {
        "shared",
        "claims_officer",
        "claims_reviewer",
    },
}


def get_allowed_access_levels(role: str | None) -> set[str]:
    return ROLE_PERMISSIONS.get(role, set())


def is_document_allowed(
    metadata: dict,
    role: str | None,
    source_types: list[str] | None = None,
    department: str | None = None,
    effective_date: date | None = None,
    version: str | None = None,
) -> bool:
    allowed_levels = get_allowed_access_levels(role)

    if not allowed_levels:
        return False

    if metadata.get("access_level") not in allowed_levels:
        return False

    if source_types and metadata.get("source_type") not in source_types:
        return False

    if department and metadata.get("department") != department:
        return False

    if version and metadata.get("version") != version:
        return False

    if effective_date:
        document_date = metadata.get("effective_date")

        if not document_date:
            return False

        try:
            if date.fromisoformat(str(document_date)) > effective_date:
                return False
        except ValueError:
            return False

    return True


def filter_documents(
    documents: list[dict],
    role: str | None,
    source_types: list[str] | None = None,
    department: str | None = None,
    effective_date: date | None = None,
    version: str | None = None,
) -> list[dict]:
    return [
        document
        for document in documents
        if is_document_allowed(
            metadata=document["metadata"],
            role=role,
            source_types=source_types,
            department=department,
            effective_date=effective_date,
            version=version,
        )
    ]