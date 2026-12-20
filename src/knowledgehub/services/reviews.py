import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


DB_PATH = (
    Path(__file__).resolve().parents[3]
    / "storage"
    / "reviews"
    / "reviews.sqlite"
)


@contextmanager
def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_review_db():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                review_id TEXT PRIMARY KEY,
                claim_id TEXT NOT NULL,
                thread_id TEXT NOT NULL UNIQUE,
                ai_recommendation TEXT NOT NULL,
                rationale TEXT NOT NULL,
                evidence_references TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS review_audit (
                audit_id TEXT PRIMARY KEY,
                review_id TEXT NOT NULL,
                reviewer_id TEXT,
                decision TEXT NOT NULL,
                old_status TEXT,
                new_status TEXT NOT NULL,
                reason TEXT,
                sanctioned_amount REAL,
                timestamp TEXT NOT NULL
            )
        """)
        columns = {
    row["name"]
    for row in connection.execute("PRAGMA table_info(reviews)")
}
        if "sanctioned_amount" not in columns:
            connection.execute(
        "ALTER TABLE reviews ADD COLUMN sanctioned_amount REAL"
    )
        audit_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(review_audit)")
        }
        if "sanctioned_amount" not in audit_columns:
            connection.execute(
                "ALTER TABLE review_audit ADD COLUMN sanctioned_amount REAL"
            )


def create_review_request(
    claim_id: str,
    thread_id: str,
    recommendation: str,
    rationale: str,
    evidence_references: list[str],
) -> dict:
    initialize_review_db()

    with get_connection() as connection:
        existing = connection.execute(
            "SELECT * FROM reviews WHERE thread_id = ?",
            (thread_id,),
        ).fetchone()

        if existing:
            if existing["claim_id"] != claim_id:
                raise ValueError("Thread belongs to another claim")

            return get_review_request(existing["review_id"])

        review_id = str(uuid4())
        timestamp = datetime.now(timezone.utc).isoformat()

        connection.execute(
            """
            INSERT INTO reviews (
                review_id,
                claim_id,
                thread_id,
                ai_recommendation,
                rationale,
                evidence_references,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                review_id,
                claim_id,
                thread_id,
                recommendation,
                rationale,
                json.dumps(evidence_references),
                "pending_review",
                timestamp,
            ),
        )

        connection.execute(
            """
            INSERT INTO review_audit (
                audit_id,
                review_id,
                reviewer_id,
                decision,
                old_status,
                new_status,
                reason,
                timestamp
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                review_id,
                None,
                "review_created",
                None,
                "pending_review",
                rationale,
                timestamp,
            ),
        )

    return get_review_request(review_id)


def get_review_request(review_id: str) -> dict | None:
    initialize_review_db()

    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM reviews WHERE review_id = ?",
            (review_id,),
        ).fetchone()

    if row is None:
        return None

    result = dict(row)

    result["evidence_references"] = json.loads(
        result["evidence_references"]
    )

    return result


def get_review_audit(review_id: str) -> list[dict]:
    initialize_review_db()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM review_audit
            WHERE review_id = ?
            ORDER BY timestamp, audit_id
            """,
            (review_id,),
        ).fetchall()

    return [dict(row) for row in rows]
def save_review_decision(
    review_id: str,
    reviewer_id: str,
    decision: str,
    new_status: str,
    reason: str,
    sanctioned_amount: float | None = None,
) -> dict:
    initialize_review_db()

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        review = connection.execute(
            "SELECT * FROM reviews WHERE review_id = ?",
            (review_id,),
        ).fetchone()

        if review is None:
            raise ValueError("Review not found")

        if review["status"] != "pending_review":
            raise ValueError("Review already processed")

        old_status = review["status"]

        connection.execute(
                """
                UPDATE reviews
                SET status = ?, sanctioned_amount = ?
                WHERE review_id = ?
                """,
                (new_status, sanctioned_amount, review_id),
            )

        connection.execute(
            """
            INSERT INTO review_audit (
                audit_id, review_id, reviewer_id, decision, old_status,
                new_status, reason, sanctioned_amount, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()), review_id, reviewer_id, decision, old_status,
                new_status, reason, sanctioned_amount, timestamp,
            ),
        )

    return get_review_request(review_id)
