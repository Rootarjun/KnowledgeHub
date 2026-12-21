from knowledgehub.schemas.specialists import CoordinatorFinding
from knowledgehub.observability.logging_config import trace_agent


@trace_agent("agent_coordinator")
def coordinate_assessment(
    claim: dict,
    policy_result: dict,
    estimate: dict,
    policy_finding: dict,
    evidence_finding: dict,
) -> dict:
    if not policy_result.get("ok", False):
        recommendation = "needs_review"

    elif not policy_result.get("policy_active_on_date", False):
        recommendation = "needs_review"

    elif evidence_finding["missing_evidence"]:
        recommendation = "needs_information"

    else:
        recommendation = "approved"

    summary = (
        f"Claim {claim['claim_id']} concerns "
        f"{claim['damage_type']} damage. "
        f"Policy coverage result: "
        f"{policy_result.get('coverage_result', 'unknown')}. "
        f"Indicative repair estimate: "
        f"{estimate.get('total', 'unavailable')} "
        f"{estimate.get('currency', '')}."
    )

    result = CoordinatorFinding(
        summary=summary,
        policy_finding=policy_finding,
        evidence_finding=evidence_finding,
        recommendation=recommendation,
        uncertainty=(
            "This is a preliminary assessment. "
            "Final decisions require human review."
        ),
    )

    return result.model_dump()
