"""Read claim choices and their latest human-review state from local SQLite."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CLAIMS_DB = PROJECT_ROOT / "data" / "synthetic_db" / "claims.sqlite"
REVIEWS_DB = PROJECT_ROOT / "storage" / "reviews" / "reviews.sqlite"


def filter_claim_choices(claims: list[dict], selected_filter: str) -> list[dict]:
    if selected_filter == "Already reviewed":
        return [claim for claim in claims if claim["reviewed"]]
    if selected_filter == "Left to review":
        return [claim for claim in claims if not claim["reviewed"]
                and claim["review_status"] != "pending_review"]
    return claims


def read_claim_choices() -> list[dict]:
    if not CLAIMS_DB.is_file():
        raise FileNotFoundError(f"Claims database not found: {CLAIMS_DB}")

    with closing(sqlite3.connect(CLAIMS_DB.as_uri() + "?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        claim_rows = connection.execute(
            "SELECT * FROM claims ORDER BY claim_id"
        ).fetchall()

    latest_reviews = {}
    if REVIEWS_DB.is_file():
        with closing(sqlite3.connect(REVIEWS_DB.as_uri() + "?mode=ro", uri=True)) as connection:
            tables = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            review_rows = []
            if {"reviews", "review_audit"} <= tables:
                review_rows = connection.execute(
                    """SELECT r.claim_id, r.status, r.created_at, r.review_id,
                              r.sanctioned_amount,
                              (SELECT a.decision FROM review_audit AS a
                               WHERE a.review_id = r.review_id
                               AND a.decision != 'review_created'
                               ORDER BY a.timestamp DESC, a.audit_id DESC
                               LIMIT 1) AS review_decision,
                              EXISTS (
                                  SELECT 1 FROM review_audit AS a
                                  WHERE a.review_id = r.review_id
                                  AND a.decision IN (
                                      'approve', 'override', 'request_more_information', 'reject'
                                  )
                              ) AS has_decision
                       FROM reviews AS r
                       ORDER BY r.created_at DESC, r.review_id DESC"""
                ).fetchall()
        for claim_id, status, _, review_id, sanctioned_amount, decision, has_decision in review_rows:
            latest_reviews.setdefault(claim_id, {
                "review_status": status,
                "review_id": review_id,
                "review_decision": decision,
                "sanctioned_amount": sanctioned_amount,
                "reviewed": bool(has_decision),
            })

    return [
        {
            **dict(row),
            "evidence_present": json.loads(row["evidence_present"]),
            "evidence_missing": json.loads(row["evidence_missing"]),
            **latest_reviews.get(row["claim_id"], {
                "review_status": None,
                "review_id": None,
                "review_decision": None,
                "sanctioned_amount": None,
                "reviewed": False,
            }),
        }
        for row in claim_rows
    ]
