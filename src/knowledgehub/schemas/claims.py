from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator

from knowledgehub.repositories.claims import get_rate_card


EVIDENCE_OPTIONS = (
    "incident_description",
    "front_photo",
    "close_up_damage_photos",
    "policy_schedule",
    "vehicle_registration",
    "inspection_findings",
)
CLAIM_STATUS_OPTIONS = ("registered", "under_review", "pending_documents", "pending_review", "escalated", "closed")
ASSIGNED_TEAM_OPTIONS = ("motor_assessment", "claims_operations", "claims_review")


class ClaimCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_number: str = Field(min_length=1)
    incident_date: date
    claim_status: str
    vehicle_type: str
    damage_type: str
    severity: str
    reported_description: str = Field(min_length=1)
    estimated_damage_amount: float = Field(ge=0)
    assigned_team: str
    evidence_present: list[str] = Field(default_factory=list)

    @field_validator("policy_number", "reported_description")
    @classmethod
    def nonempty_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be empty")
        return value

    @field_validator("claim_status")
    @classmethod
    def valid_claim_status(cls, value: str) -> str:
        if value not in CLAIM_STATUS_OPTIONS:
            raise ValueError("Invalid claim status")
        return value

    @field_validator("assigned_team")
    @classmethod
    def valid_assigned_team(cls, value: str) -> str:
        if value not in ASSIGNED_TEAM_OPTIONS:
            raise ValueError("Invalid assigned team")
        return value

    @field_validator("damage_type", "vehicle_type", "severity")
    @classmethod
    def valid_rate_card_choice(cls, value: str, info) -> str:
        rate_card = get_rate_card()
        choices = {
            "damage_type": rate_card["damage_types"],
            "vehicle_type": rate_card["labour_rate_per_hour"],
            "severity": rate_card["severity_multiplier"],
        }[info.field_name]
        if value not in choices:
            raise ValueError(f"Invalid {info.field_name.replace('_', ' ')}")
        return value

    @field_validator("evidence_present")
    @classmethod
    def valid_evidence(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)) or any(value not in EVIDENCE_OPTIONS for value in values):
            raise ValueError("Invalid evidence selection")
        return values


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
