from pydantic import BaseModel, Field


class PolicyFinding(BaseModel):
    applicable_clauses: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    explanation: str


class EvidenceFinding(BaseModel):
    required_evidence: list[str] = Field(default_factory=list)
    present_evidence: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    next_step: str
    citations: list[str] = Field(default_factory=list)


class CoordinatorFinding(BaseModel):
    summary: str
    policy_finding: PolicyFinding
    evidence_finding: EvidenceFinding
    recommendation: str
    uncertainty: str