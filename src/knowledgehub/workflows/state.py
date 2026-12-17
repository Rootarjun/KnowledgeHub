from typing import Any, TypedDict


class ClaimAssessmentState(TypedDict):
    claim_id: str
    claim: dict[str, Any]
    role: str
    thread_id: str
    policy_result: dict[str, Any]
    retrieved_evidence: list[dict[str, Any]]
    estimate: dict[str, Any]
    preliminary_report: dict[str, Any]
    missing_information: list[str]
    errors: list[str]
    status: str
    policy_finding: dict
    evidence_finding: dict
    coordinator_finding: dict
    review_id: str | None
    review_decision: dict
def create_initial_state(
    claim_id: str,
    user_id: str,
    role: str,
    thread_id: str,

) -> ClaimAssessmentState:
    return {
        "claim_id": claim_id,
        "user_id": user_id,
        "role": role,
        "claim": {},
        "policy_result": {},
        "thread_id": thread_id,

        "retrieved_evidence": [],
        "estimate": {},
        "preliminary_report": {},
        "missing_information": [],
        "errors": [],
        "status": "pending",
        "policy_finding": {},
        "evidence_finding": {},
        "coordinator_finding": {},
        "review_id": None,
        "review_decision": {},
    }