import sqlite3

import pytest

from knowledgehub.schemas.reviews import ReviewDecision
from knowledgehub.services import reviews


def test_override_requires_a_new_recommendation():
    with pytest.raises(ValueError, match="new recommendation"):
        ReviewDecision(decision="override", reason="Incorrect assessment")


def test_override_updates_review_and_audit(tmp_path, monkeypatch):
    monkeypatch.setattr(reviews, "DB_PATH", tmp_path / "reviews.sqlite")
    review = reviews.create_review_request(
        claim_id="CLM-1004",
        thread_id="test-thread",
        recommendation="needs_review",
        rationale="Needs review",
        evidence_references=[],
    )
    updated = reviews.save_review_decision(
        review_id=review["review_id"],
        reviewer_id="reviewer",
        decision="override",
        new_status="needs_information",
        reason="Additional photos required",
    )

    assert updated["status"] == "needs_information"
    audit = reviews.get_review_audit(review["review_id"])
    assert audit[-1]["decision"] == "override"
    assert audit[-1]["reason"] == "Additional photos required"

    with sqlite3.connect(reviews.DB_PATH) as connection:
        assert connection.execute(
            "SELECT status FROM reviews WHERE review_id = ?", (review["review_id"],)
        ).fetchone()[0] == "needs_information"
