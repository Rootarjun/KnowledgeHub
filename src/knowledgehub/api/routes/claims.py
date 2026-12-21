from fastapi import APIRouter, Depends
import logging
import time

from knowledgehub.api.auth import get_current_user, get_claim_submitter, get_staff_user
from knowledgehub.repositories.claims import create_claim
from knowledgehub.schemas.claims import ClaimCreate
from scripts.demo_workflow import run_assessment
from uuid import uuid4

from knowledgehub.workflows.graph import get_workflow
from knowledgehub.workflows.state import create_initial_state
from knowledgehub.services.reviews import get_review_request
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from knowledgehub.api.sse import event
from knowledgehub.api.rate_limit import AI_REQUEST_LIMIT, limiter
from knowledgehub.observability.logging_config import log_event
from knowledgehub.services.reviews import (
    get_connection,
    initialize_review_db,
)


router = APIRouter(prefix="/claims", tags=["Claims"])
logger = logging.getLogger(__name__)

STEP_MESSAGES = {
    "load_claim": "Claim lookup complete",
    "check_policy": "Policy coverage check complete",
    "retrieve_evidence": "Policy information retrieved",
    "calculate_estimate": "Repair estimate calculated",
    "prepare_assessment": "Preliminary assessment prepared",
    "policy_specialist": "Policy evidence analyzed",
    "evidence_specialist": "Evidence requirements analyzed",
    "assessment_coordinator": "Specialist findings combined",
    "create_review_request": "Review request created",
    "await_human_review": "Waiting for human review",
}


def stream_claim_workflow(claim_id: str, user: dict, for_review: bool):
    if user["role"] not in {"claims_officer", "claims_reviewer"}:
        raise HTTPException(status_code=403, detail="Staff access required")
    thread_id = str(uuid4())
    state = create_initial_state(
        claim_id=claim_id, user_id=user["user_id"],
        role=user["role"], thread_id=thread_id,
    )
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 20}

    def events():
        started = time.perf_counter()
        status = "success"
        try:
            yield event("status", {"message": "Starting claim workflow"})
            yield event("status", {"message": "Executing claim lookup tool"})
            trace = []
            with get_workflow(include_review=for_review) as workflow:
                for update in workflow.stream(state, config=config, stream_mode="updates"):
                    for node, output in update.items():
                        if node == "__interrupt__":
                            continue
                        label = STEP_MESSAGES.get(node, node.replace("_", " ").title())
                        trace.append({"node": node, "status": output.get("status", "completed") if isinstance(output, dict) else "completed"})
                        yield event("status", {"message": label})
                final_state = workflow.get_state(config).values

            if final_state.get("errors"):
                status = "error"
                yield event("result", {
                    "claim_id": claim_id, "status": "error",
                    "errors": final_state["errors"], "trace": trace,
                })
                return

            if for_review:
                review_id = final_state.get("review_id")
                if not review_id:
                    status = "error"
                    yield event("error", {"message": "Workflow did not create a review request."})
                    return
                review = get_review_request(review_id)
                result = {
                    "claim_id": claim_id, "review_id": review_id,
                    "thread_id": thread_id,
                    "ai_recommendation": review["ai_recommendation"],
                    "status": review["status"],
                    "evidence_references": review["evidence_references"],
                }
            else:
                report = final_state.get("preliminary_report", {})
                result = {
                    "claim_id": claim_id,
                    "report": report,
                    "policy_status": report.get("policy_status"),
                    "coverage_result": report.get("coverage_result"),
                    "citations": report.get("citations", []),
                    "missing_information": report.get("missing_information", []),
                    "estimate": report.get("estimate", {}),
                    "recommendation": final_state["status"],
                    "status": final_state["status"],
                    "errors": final_state.get("errors", []),
                    "trace": trace,
                }
            yield event("result", result)
        except Exception as error:
            status = "error"
            log_event("backend", "claim_stream_error", level=logging.ERROR,
                      error_type=type(error).__name__)
            yield event("error", {"message": "The claim workflow could not be completed. Please try again."})
        finally:
            log_event("backend", "stream_end", route="/claims/workflow/stream",
                      status=status, duration_ms=round((time.perf_counter() - started) * 1000, 2))

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/{claim_id}/preliminary-assessment/stream")
@limiter.shared_limit(AI_REQUEST_LIMIT, scope="ai_requests")
def preliminary_assessment_stream(request: Request, claim_id: str, user: dict = Depends(get_staff_user)):
    return stream_claim_workflow(claim_id, user, for_review=False)


@router.post("/{claim_id}/submit-for-review/stream")
@limiter.shared_limit(AI_REQUEST_LIMIT, scope="ai_requests")
def submit_for_review_stream(request: Request, claim_id: str, user: dict = Depends(get_staff_user)):
    return stream_claim_workflow(claim_id, user, for_review=True)


@router.post("/{claim_id}/preliminary-assessment")
@limiter.shared_limit(AI_REQUEST_LIMIT, scope="ai_requests")
def preliminary_assessment(
    request: Request,
    claim_id: str,
    user: dict = Depends(get_staff_user),
):
    state, trace = run_assessment(
        claim_id=claim_id,
        user_id=user["user_id"],
        role=user["role"],
    )

    report = state["preliminary_report"]

    return {
        "claim_id": claim_id,
        "report": report,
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


@router.post("", status_code=201)
def create_claim_route(
    request: ClaimCreate,
    user: dict = Depends(get_claim_submitter),
):
    try:
        return create_claim(request)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/{claim_id}/submit-for-review")
@limiter.shared_limit(AI_REQUEST_LIMIT, scope="ai_requests")
def submit_for_review(
    request: Request,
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

    with get_workflow(include_review=True) as workflow:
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
