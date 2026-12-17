from fastapi import APIRouter, Depends, HTTPException

from knowledgehub.api.routes.knowledge import get_current_user
from knowledgehub.services.reviews import (
    get_connection,
    get_review_audit,
)


router = APIRouter(prefix="/cases", tags=["Cases"])


@router.get("/{case_id}/audit")
def get_case_audit(
    case_id: str,
    user: dict = Depends(get_current_user),
):
    if not user["user_id"] or user["role"] != "claims_reviewer":
        raise HTTPException(
            status_code=403,
            detail="Reviewer access required",
        )

    with get_connection() as connection:
        reviews = connection.execute(
            """
            SELECT review_id, ai_recommendation, status, created_at
            FROM reviews
            WHERE claim_id = ?
            ORDER BY created_at
            """,
            (case_id,),
        ).fetchall()

    if not reviews:
        raise HTTPException(
            status_code=404,
            detail="Case not found",
        )

    history = []

    for review in reviews:
        history.append({
            "review_id": review["review_id"],
            "ai_recommendation": review["ai_recommendation"],
            "current_status": review["status"],
            "events": get_review_audit(review["review_id"]),
        })

    return {
        "case_id": case_id,
        "reviews": history,
    }
