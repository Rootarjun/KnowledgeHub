from knowledgehub.tools.claim_tools import (
    get_claim_details,
    lookup_policy_coverage,
    calculate_repair_estimate,
)
from knowledgehub.retrieval.hybrid import hybrid_search
from knowledgehub.workflows.state import ClaimAssessmentState
from knowledgehub.agents.policy_specialist import analyze_policy
from knowledgehub.agents.evidence_specialist import analyze_evidence
from knowledgehub.agents.assessment_coordinator import coordinate_assessment
from langgraph.types import interrupt

from knowledgehub.services.reviews import create_review_request
from knowledgehub.reliability.resilience import run_with_recovery
def load_claim(state: ClaimAssessmentState) -> dict:
    result = run_with_recovery(
        lambda: get_claim_details(state["claim_id"]),
        lambda: {"ok": False, "error_code": "CLAIM_TOOL_UNAVAILABLE"},
        name="workflow:claim", timeout=8,
    )

# - First lambda — primary call: when invoked, it calls get_claim_details() with the current claim ID.
# - Second lambda — fallback: if the primary call fails after its retry attempts, it returns a structured “claim tool unavailable” result. It doesn’t call the database.
# - name="workflow:claim": gives this operation a name for its circuit breaker and logs. Failures are tracked under this name.
# - timeout=8: each attempt is allowed up to 8 seconds. If it takes longer, run_with_recovery raises a timeout error and treats that attempt as failed.
# - result: receives whichever result succeeds: the database result from the primary, or the fallback dictionary.
    if not result["ok"]:
        return {
            "errors": [result["error_code"]],
            "status": "error",
        }

    claim = result["claim"]

    return {
        "claim": claim,
        "missing_information": claim.get("evidence_missing", []),
        "status": "claim_loaded",
    }


def check_policy(state: ClaimAssessmentState) -> dict:
    claim = state["claim"]

    result = run_with_recovery(
        lambda: lookup_policy_coverage(
            policy_number=claim["policy_number"],
            incident_date=claim["incident_date"],
            damage_type=claim["damage_type"],
        ),
        lambda: {"ok": False, "error_code": "POLICY_TOOL_UNAVAILABLE"},
        name="workflow:policy", timeout=8,
    )

    if not result["ok"]:
        return {
            "policy_result": result,
            "errors": [result["error_code"]],
            "status": "error",
        }

    return {
        "policy_result": result,
        "status": "policy_checked",
    }


def retrieve_evidence(state: ClaimAssessmentState) -> dict:
    claim = state["claim"]

    question = (
        f"What policy clauses apply to {claim['damage_type']} "
        f"under policy {claim['policy_number']}?"
    )

    evidence = hybrid_search(
        question=question,
        top_k=5,
        source_types=["policy"],
        role="claims_reviewer",
    )

    return {
        "retrieved_evidence": evidence,
        "status": "evidence_retrieved",
    }


def calculate_estimate(state: ClaimAssessmentState) -> dict:
    claim = state["claim"]

    result = run_with_recovery(
        lambda: calculate_repair_estimate(
            damage_type=claim["damage_type"],
            vehicle_type=claim["vehicle_type"],
            severity=claim["severity"],
        ),
        lambda: {"ok": False, "error_code": "ESTIMATE_TOOL_UNAVAILABLE"},
        name="workflow:estimate", timeout=8,
    )

    if not result["ok"]:
        return {
            "estimate": result,
            "errors": [result["error_code"]],
            "status": "error",
        }

    return {
        "estimate": result,
        "status": "estimate_calculated",
    }


def prepare_assessment(state: ClaimAssessmentState) -> dict:
    claim = state["claim"]
    policy = state["policy_result"]
    estimate = state["estimate"]

    citations = [
        chunk["chunk_id"]
        for chunk in state["retrieved_evidence"]
    ]

    report = {
        "claim_id": state["claim_id"],
        "summary": claim["reported_description"],
        "policy_status": policy.get("policy_active_on_date"),
        "coverage_result": policy.get("coverage_result"),
        "citations": citations,
        "missing_information": state["missing_information"],
        "estimate": estimate,
        "uncertainty": (
            "Preliminary assessment. Coverage and repair costs "
            "require human review."
        ),
    }

    return {
        "preliminary_report": report,
        "status": "assessment_prepared",
    }


def route_assessment(state: ClaimAssessmentState) -> str:
    if state["errors"]:
        return "error"

    if not state["policy_result"].get("policy_active_on_date", False):
        return "needs_review"

    if state["missing_information"]:
        return "needs_information"

    return "approved"
def policy_specialist_node(state: ClaimAssessmentState) -> dict:
    finding = analyze_policy(
        claim=state["claim"],
        policy_result=state["policy_result"],
        evidence=state["retrieved_evidence"],
    )

    return {"policy_finding": finding}
def evidence_specialist_node(state: ClaimAssessmentState) -> dict:
    claim = state["claim"]

    question = (
        f"What evidence and inspection documents are required "
        f"for {claim['damage_type']} damage?"
    )

    sop_evidence = hybrid_search(
        question=question,
        top_k=5,
        source_types=["sop"],
        role=state["role"],
    )

    finding = analyze_evidence(
        claim=claim,
        evidence=sop_evidence,
    )

    return {
        "evidence_finding": finding,
    }
def assessment_coordinator_node(state: ClaimAssessmentState) -> dict:
    finding = coordinate_assessment(
        claim=state["claim"],
        policy_result=state["policy_result"],
        estimate=state["estimate"],
        policy_finding=state["policy_finding"],
        evidence_finding=state["evidence_finding"],
    )

    report = {
        **state["preliminary_report"],
        "policy_finding": finding["policy_finding"],
        "evidence_finding": finding["evidence_finding"],
        "recommendation": finding["recommendation"],
        "uncertainty": finding["uncertainty"],
    }

    return {
        "coordinator_finding": finding,
        "preliminary_report": report,
        "status": finding["recommendation"],
    }
def supervisor_router(state: ClaimAssessmentState) -> str:
    if state["errors"]:
        return "error"

    if not state["policy_finding"]:
        return "policy_specialist"

    if not state["evidence_finding"]:
        return "evidence_specialist"

    return "assessment_coordinator"
def create_review_request_node(state: ClaimAssessmentState) -> dict:
    report = state["preliminary_report"]

    review = create_review_request(
        claim_id=state["claim_id"],
        thread_id=state["thread_id"],
        recommendation=state["coordinator_finding"]["recommendation"],
        rationale=state["coordinator_finding"]["summary"],
        evidence_references=list(dict.fromkeys(
            state["policy_finding"]["citations"]
            + state["evidence_finding"]["citations"]
        )),
    )

    return {
        "review_id": review["review_id"],
        "status": "pending_review",
    }
def await_human_review(state: ClaimAssessmentState) -> dict:
    decision = interrupt({
        "review_id": state["review_id"],
        "claim_id": state["claim_id"],
        "ai_recommendation": state["coordinator_finding"]["recommendation"],
        "message": "Waiting for human review",
    })

    return {
        "review_decision": decision,
        "status": "review_submitted",
    }
def apply_review_decision(state: ClaimAssessmentState) -> dict:
    decision = state["review_decision"]

    action = decision["decision"]

    if action == "approve":
        new_status = "approved_for_next_step"

    elif action == "override":
        new_status = decision["new_recommendation"]

    elif action == "request_more_information":
        new_status = "needs_information"

    elif action == "reject":
        new_status = "rejected"

    else:
        raise ValueError("Invalid review decision")

    return {
        "status": new_status,
    }
