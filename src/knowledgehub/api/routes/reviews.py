from fastapi import APIRouter, Depends, HTTPException

from knowledgehub.api.routes.knowledge import get_current_user
from knowledgehub.schemas.reviews import ReviewDecision
from knowledgehub.services.review_workflow import submit_review_decision

from knowledgehub.services.reviews import get_connection

router = APIRouter(prefix="/reviews", tags=["Reviews"])


@router.post("/{review_id}/decision")
def review_decision(
    review_id: str,
    request: ReviewDecision,
    user: dict = Depends(get_current_user),
):
    if user["role"] != "claims_reviewer":
        raise HTTPException(
            status_code=403,
            detail="Reviewer access required",
        )

    try:
        return submit_review_decision(
            review_id=review_id,
            reviewer_id=user["user_id"],
            decision=request,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error
@router.get("/pending")
def pending_reviews(user: dict = Depends(get_current_user)):
    if user["role"] != "claims_reviewer":
        raise HTTPException(
            status_code=403,
            detail="Reviewer access required",
        )

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                review_id,
                claim_id,
                ai_recommendation,
                rationale,
                status,
                created_at
            FROM reviews
            WHERE status = 'pending_review'
            ORDER BY created_at DESC
            """
        ).fetchall()

    return [dict(row) for row in rows]