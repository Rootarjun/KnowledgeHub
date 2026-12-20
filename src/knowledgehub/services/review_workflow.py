from langgraph.types import Command

from knowledgehub.schemas.reviews import ReviewDecision
from knowledgehub.services.reviews import (
    get_review_request,
    save_review_decision,
)
from knowledgehub.workflows.graph import get_workflow


def submit_review_decision(
    review_id: str,
    reviewer_id: str,
    decision: ReviewDecision,
) -> dict:
    review = get_review_request(review_id)

    if review is None:
        raise ValueError("Review not found")

    if review["status"] != "pending_review":
        raise ValueError("Review already processed")

    config = {
        "configurable": {
            "thread_id": review["thread_id"],
        },
        "recursion_limit": 20,
    }

    with get_workflow(include_review=True) as workflow:
        snapshot = workflow.get_state(config)

        if not snapshot.next or "await_human_review" not in snapshot.next:
            raise ValueError("Workflow is not waiting for review")

        result = workflow.invoke(
            Command(resume=decision.model_dump()),
            config=config,
        )

    new_status = result["status"]

    save_review_decision(
        review_id=review_id,
        reviewer_id=reviewer_id,
        decision=decision.decision,
        new_status=new_status,
        reason=decision.reason,
        sanctioned_amount=decision.sanctioned_amount
    )

    return {
        "review_id": review_id,
        "claim_id": review["claim_id"],
        "ai_recommendation": review["ai_recommendation"],
        "human_decision": decision.model_dump(),
        "final_status": new_status,
        "sanctioned_amount": decision.sanctioned_amount
    }
