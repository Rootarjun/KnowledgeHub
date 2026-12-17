from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class DocumentMetadata(BaseModel):
    document_id: str = Field(min_length=1)
    source_type: Literal["policy", "sop", "historical_claim"]
    title: str = Field(min_length=1)
    effective_date: date | None = None
    created_date: date | None = None
    version: str = Field(min_length=1)
    department: str = Field(min_length=1)
    access_level: str = Field(min_length=1)
    page: int | None = None
    section: str | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.source_type == "historical_claim":
            if self.created_date is None:
                raise ValueError("Historical claims require created_date")
        elif self.effective_date is None:
            raise ValueError("Policies and SOPs require effective_date")

        return self