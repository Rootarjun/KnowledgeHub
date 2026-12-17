from fastapi import APIRouter, Depends

from knowledgehub.api.routes.knowledge import get_current_user
from scripts.demo_workflow import run_assessment
from uuid import uuid4

from knowledgehub.workflows.graph import get_workflow
from knowledgehub.workflows.state import create_initial_state
from knowledgehub.services.reviews import get_review_request
from fastapi import APIRouter, Depends, HTTPException
from knowledgehub.services.reviews import (
    get_connection,
    initialize_review_db,
)


router = APIRouter(prefix="/claims", tags=["Claims"])


@router.post("/{claim_id}/preliminary-assessment")
def preliminary_assessment(
    claim_id: str,
    user: dict = Depends(get_current_user),
):
    state, trace = run_assessment(
        claim_id=claim_id,
        user_id=user["user_id"],
        role=user["role"],
    )

    report = state["preliminary_report"]

    return {
        "claim_id": claim_id,
        "policy_status": report.get("policy_status"),
        "coverage_result": report.get("coverage_result"),
        "citations": report.get("citations", []),
        "missing_information": report.get(
            "missing_information", []
        ),
        "estimate": report.get("estimate", {}),
        "recommendation": state["status"],
        "status": state["status"],
        "errors": state["errors"],
        "trace": trace,
    }
@router.post("/{claim_id}/submit-for-review")
def submit_for_review(
    claim_id: str,
    user: dict = Depends(get_current_user),
):
    if not user["user_id"] or user["role"] not in {
        "claims_officer",
        "claims_reviewer",
    }:
        raise HTTPException(
            status_code=403,
            detail="Access denied",
        )

    thread_id = str(uuid4())

    state = create_initial_state(
        claim_id=claim_id,
        user_id=user["user_id"],
        role=user["role"],
        thread_id=thread_id,
    )

    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 20,
    }

    with get_workflow() as workflow:
        result = workflow.invoke(state, config=config)
        snapshot = workflow.get_state(config)
        final_state = snapshot.values

    if final_state["errors"]:
        return {
            "claim_id": claim_id,
            "status": "error",
            "errors": final_state["errors"],
        }

    review_id = final_state["review_id"]

    if not review_id or not result.get("__interrupt__"):
        raise HTTPException(
            status_code=500,
            detail="Workflow did not pause for review",
        )

    review = get_review_request(review_id)

    return {
        "claim_id": claim_id,
        "review_id": review_id,
        "thread_id": thread_id,
        "ai_recommendation": review["ai_recommendation"],
        "status": review["status"],
        "evidence_references": review["evidence_references"],
    }
@router.get("/my-reviews")
def get_my_reviews(
    user: dict = Depends(get_current_user),
):
    if not user["user_id"] or user["role"] not in {
            "claims_officer",
            "claims_reviewer",
        }:
            raise HTTPException(
                status_code=403,
                detail="Access denied",
            )

    initialize_review_db()
    with get_connection() as connection:

        rows = connection.execute(
        """
        SELECT
            r.review_id,
            r.claim_id,
            r.ai_recommendation,
            r.status,
            r.created_at,
            r.sanctioned_amount,
            a.decision AS reviewer_decision,
            a.reason AS reviewer_remarks,
            a.reviewer_id,
            a.timestamp AS reviewed_at
        FROM reviews r
        LEFT JOIN review_audit a
            ON a.audit_id = (
                SELECT audit_id
                FROM review_audit
                WHERE review_id = r.review_id
                AND decision != 'review_created'
                ORDER BY timestamp DESC, audit_id DESC
                LIMIT 1
            )
        ORDER BY r.created_at DESC
        """
    ).fetchall()

    return [dict(row) for row in rows]