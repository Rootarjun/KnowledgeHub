from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ReviewDecision(BaseModel):
    decision: Literal[
        "approve",
        "override",
        "request_more_information",
    ]

    reason: str = ""
    new_recommendation: str | None = None
    missing_items: list[str] = Field(default_factory=list)
    sanctioned_amount: float | None = Field(default=None, ge=0)


    @model_validator(mode="after")
    
    def validate_decision(self):
        if self.decision == "override":
            if not self.reason.strip():
                raise ValueError("Override requires a reason")
        if self.sanctioned_amount is not None and self.decision != "approve":
            raise ValueError("Sanctioned amount is allowed only for approval")

            if not self.new_recommendation:
                raise ValueError("Override requires a new recommendation")

        if self.decision == "request_more_information":
            if not self.missing_items:
                raise ValueError("Missing information items are required")

        return self