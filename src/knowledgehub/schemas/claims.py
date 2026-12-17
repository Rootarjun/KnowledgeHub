from datetime import date

from pydantic import BaseModel, Field, field_validator


class ClaimDetailsInput(BaseModel):
    claim_id: str = Field(min_length=1)


class PolicyCoverageInput(BaseModel):
    policy_number: str = Field(min_length=1)
    incident_date: date
    damage_type: str = Field(min_length=1)


class RepairEstimateInput(BaseModel):
    damage_type: str = Field(min_length=1)
    vehicle_type: str = Field(min_length=1)
    severity: str = Field(min_length=1)

    @field_validator("damage_type", "vehicle_type", "severity")
    @classmethod
    def validate_text(cls, value: str) -> str:
        value = value.strip().lower()

        if not value:
            raise ValueError("Value cannot be empty")

        return value